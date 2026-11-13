#!/usr/bin/env python3
"""Optional rea-video analysis adapter. No generation, installation or global preference writes."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

from media_runtime import RUNTIME

SCHEMA = 'video_recreation.analysis.v1'
REVIEW_SCHEMA = 'video_recreation.review.v1'
LABELS = {'live_action', 'ai_video', 'avatar', 'cg_3d', 'anim_2d', 'stop_motion',
          'code_render', 'screen_capture', 'still_motion', 'static_hold'}
STATUS_ZH = {'needs_review':'待看图复核', 'unresolved':'来源未定',
             'disputed':'机器与复核有分歧', 'reviewed_estimate':'已复核的推测', 'user_confirmed':'用户明确确认'}


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def top(probs):
    valid = {k: float(v) for k, v in (probs or {}).items()
             if k in LABELS and isinstance(v, (int, float)) and math.isfinite(v) and v > 0}
    return max(valid, key=valid.get) if valid else None


def number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(name + ' must be a finite number')
    return float(value)


def validate_source(b):
    if b.get('schema') != 'rea_video.breakdown.v1':
        raise ValueError('Unsupported rea-video schema; preserve source and inspect before adapting')
    if not isinstance(b.get('source'), dict) or not isinstance(b.get('shots'), list) or not b['shots']:
        raise ValueError('Missing source or shots')
    duration = number(b['source'].get('duration'), 'duration')
    if duration <= 0:
        raise ValueError('Source duration must be positive')
    seen, last = set(), 0.0
    for s in b['shots']:
        sid = s.get('id')
        a, z = number(s.get('start'), 'shot start'), number(s.get('end'), 'shot end')
        if not isinstance(sid, str) or sid in seen or a < 0 or z <= a or a < last - .002 or z > duration + .05:
            raise ValueError('Invalid or overlapping source shot intervals')
        seen.add(sid); last = z
        if not isinstance(s.get('base'), dict) or s['base'].get('label') not in LABELS:
            raise ValueError('Unknown or missing source classification')
        for key in ('start_frame', 'end_frame'):
            if s.get(key) is not None and (type(s[key]) is not int or s[key] < 0):
                raise ValueError('Invalid source frame index')
        if s.get('start_frame') is not None and s.get('end_frame') is not None and s['end_frame'] <= s['start_frame']:
            raise ValueError('Invalid half-open frame interval')
    return seen


def review_template(b, sha):
    return {'schema': REVIEW_SCHEMA, 'input_sha256': sha, 'by': '',
            'audio': {'listening': 'not_checked', 'notes': ''},
            'shots': [{'id': s['id'], 'visual_status': 'not_checked', 'evidence': [],
                       'observations': [], 'interpretations': [],
                       'conclusion': {'status': 'needs_review', 'label': None, 'reason': '', 'user_quote': ''},
                       'layers_review': {'status': 'not_checked', 'rejected_indices': [], 'reason': ''},
                       'action_events': [], 'preserve': {}, 'changes': {},
                       'recreation': {'route': None, 'generation_unit': None, 'capability_check': 'not_checked'}}
                      for s in b['shots']]}


def validate_review(review, b, sha):
    if review.get('schema') != REVIEW_SCHEMA or review.get('input_sha256') != sha:
        raise ValueError('Review does not match this exact source snapshot; do not transfer by shot ID alone')
    source = {s['id']: s for s in b['shots']}
    rows = review.get('shots', [])
    if not isinstance(rows, list) or len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate or invalid review shots')
    for r in rows:
        if r['id'] not in source:
            raise ValueError('Review refers to an unknown shot')
        s = source[r['id']]
        visual = r.get('visual_status', 'not_checked')
        if visual not in ('checked', 'not_checked'):
            raise ValueError('Invalid visual_status')
        if visual == 'checked' and (not review.get('by') or not r.get('evidence')):
            raise ValueError('A checked visual review needs reviewer and evidence')
        for key in ('evidence', 'observations', 'interpretations'):
            values = r.get(key, [])
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValueError(key + ' must be a list of text entries')
        c = r.get('conclusion', {})
        if c.get('status', 'needs_review') not in STATUS_ZH:
            raise ValueError('Invalid conclusion status')
        if c.get('label') is not None and c['label'] not in LABELS:
            raise ValueError('Unknown conclusion label')
        if c.get('status') in ('reviewed_estimate', 'user_confirmed'):
            if not c.get('label') or not c.get('reason'):
                raise ValueError('A conclusion needs a label and reason')
            if c['status'] == 'user_confirmed' and not c.get('user_quote'):
                raise ValueError('Only explicit user statements can be user_confirmed')
            if c['status'] == 'reviewed_estimate' and visual != 'checked':
                raise ValueError('An estimate cannot be reviewed without visual evidence')
        layers = r.get('layers_review', {})
        if layers.get('status', 'not_checked') not in ('checked', 'not_checked'):
            raise ValueError('Invalid layers review status')
        if layers.get('status') == 'checked' and visual != 'checked':
            raise ValueError('Checked layers require visual evidence')
        rejected = layers.get('rejected_indices', [])
        if any(type(i) is not int or i < 0 or i >= len(s.get('layers', [])) for i in rejected):
            raise ValueError('Rejected overlay index is out of range')
        if rejected and (visual != 'checked' or layers.get('status') != 'checked' or not layers.get('reason')):
            raise ValueError('Overlay removal requires a checked visual review and reason')
        ids = set()
        for e in r.get('action_events', []):
            a, z = number(e.get('source_start_s'), 'action start'), number(e.get('source_end_s'), 'action end')
            if not e.get('id') or e['id'] in ids or a < s['start']-.002 or z > s['end']+.002 or z <= a:
                raise ValueError('Action interval/ID is invalid for this shot')
            ids.add(e['id'])
            if not e.get('evidence') or e.get('visibility') not in ('visible','partial','occluded','unknown'):
                raise ValueError('Action events need evidence and visibility')
            # Frames are optional; seconds are never converted by assuming constant FPS.
            if 'source_start_frame' in e or 'source_end_frame' in e:
                af, zf = e.get('source_start_frame'), e.get('source_end_frame')
                if type(af) is not int or type(zf) is not int or zf <= af:
                    raise ValueError('Invalid action frame interval')
                if s.get('start_frame') is None or s.get('end_frame') is None or af < s['start_frame'] or zf > s['end_frame']:
                    raise ValueError('Action frames outside source shot')
    audio = review.get('audio', {})
    if audio.get('listening', 'not_checked') not in ('checked', 'not_checked'):
        raise ValueError('Invalid listening status')
    if audio.get('listening') == 'checked' and (not audio.get('notes') or not review.get('by')):
        raise ValueError('Audio listening needs reviewer and actual notes')


def normalize(b, sha, source_path, review=None):
    validate_source(b)
    if review:
        validate_review(review, b, sha)
    answers = {s['id']: s for s in (review or {}).get('shots', [])}
    rows = []
    total = sum(s['end']-s['start'] for s in b['shots'])
    for s in b['shots']:
        base, old = s.get('base') or {}, s.get('review') or {}
        machine = base.get('label')
        visual_label = top(old.get('raw_probs') or old.get('label_probs'))
        review_stored = bool(visual_label)
        conflict = bool((visual_label and machine != visual_label) or base.get('disputed'))
        status = 'disputed' if conflict else ('unresolved' if base.get('uncertain') else
                 ('reviewed_estimate' if review_stored else 'needs_review'))
        r = answers.get(s['id'], {})
        c = r.get('conclusion', {})
        explicit = c.get('status') not in (None, 'needs_review')
        # User truth already recorded by rea-video remains separate from inferred probabilities.
        user = s.get('user') or {}
        if user.get('label') in LABELS:
            status = 'user_confirmed'
        if explicit:
            status = c['status']
        label = c.get('label') if explicit else user.get('label') or (visual_label if review_stored else machine)
        if status in ('unresolved','disputed','needs_review'):
            label = None
        rejected = set(r.get('layers_review', {}).get('rejected_indices', []))
        rows.append({
            'id': s['id'], 'source_interval': {'start_s': s['start'], 'end_s': s['end'],
                'start_frame': s.get('start_frame'), 'end_frame': s.get('end_frame'), 'frame_convention':'[start,end)'},
            'machine': {'label':machine, 'score':base.get('confidence'),
                'score_kind':'heuristic_not_calibrated_probability', 'evidence':base.get('evidence', []),
                'duration_share':(s['end']-s['start'])/total},
            'upstream_review': {'stored': review_stored, 'preferred_label':visual_label,
                'conflicts_with_machine': conflict, 'fusion_used':'not_exposed_by_upstream',
                'decision_changed_from_deterministic':machine != top((s.get('deterministic') or {}).get('probs'))
                    if top((s.get('deterministic') or {}).get('probs')) else None,
                'upstream_decided_by':base.get('decided_by')},
            'local_review_applied':bool(r),
            'conclusion': {'status':status, 'label':label, 'reason':c.get('reason') or
                ('机器与看图意见不一致，不能自动消除争议。' if conflict else '来源判断是推测，分类分数和时长占比分开解释。')},
            'visual_status':r.get('visual_status', 'checked' if review_stored else 'not_checked'),
            'evidence': r.get('evidence', []) or old.get('evidence', []),
            'evidence_assets': s.get('assets', {}), 'observations':r.get('observations', []),
            'interpretations':r.get('interpretations', []),
            'layers': [{'index':i,'candidate':layer,'review_status':'rejected' if i in rejected else
                        ('checked' if r.get('layers_review',{}).get('status')=='checked' else 'not_checked')}
                       for i,layer in enumerate(s.get('layers', []))],
            'layers_review_reason':r.get('layers_review',{}).get('reason',''),
            'action_events':r.get('action_events', []), 'preserve':r.get('preserve', {}), 'changes':r.get('changes', {}),
            'recreation':r.get('recreation') or {'route':None,'generation_unit':None,'capability_check':'not_checked'},
            'material_candidates':s.get('material', {}), 'lighting_camera_candidates':s.get('aspects', {}),
            'embedded_asset_candidates':s.get('embedded_assets', []),
            'ai_edit_candidates':old.get('ai_edits', []),
            'execution_status':'not_started'})
    audio = b.get('audio', {})
    return {'schema':SCHEMA, 'input':{'path':str(source_path), 'sha256':sha, 'rea_schema':b['schema']},
            'source':b['source'], 'shots':rows,
            'summary':{'shots':len(rows), 'unresolved_shots':[s['id'] for s in rows if s['conclusion']['status'] in
                       ('needs_review','unresolved','disputed')], 'note':'类别时长占比不等于来源确定性；没有确认的原始模型、提示词或 seed。'},
            'audio':{'measurements':audio,'stems':b.get('stems',{}),
                     'sfx_candidates':b.get('audio_plan',{}).get('sfx_merged',[]),
                     'source_candidates':b.get('sound_sources',{}),
                     'listening':(review or {}).get('audio',{}).get('listening','not_checked'),
                     'listening_notes':(review or {}).get('audio',{}).get('notes',''),
                     'source_status':'unresolved'},
            'packaging_candidates':b.get('packaging',{}),
            'global_layer_candidates':b.get('global_layers',[]),
            'upstream_generation_plan':{'status':'planning_only_not_a_selected_model', 'plan':b.get('production_plan',{})},
            'validation':{'technical':'not_checked','visual':'checked' if all(s['visual_status']=='checked' for s in rows) else 'not_checked',
                          'action_fidelity':'not_checked','continuity':'not_checked','generated_video':'not_checked',
                          'audio_listening':(review or {}).get('audio',{}).get('listening','not_checked')},
            'external_vlm':b.get('whole_video_vlm') or b.get('analysis',{}).get('vlm',{}),
            'review_by':(review or {}).get('by') or b.get('analysis',{}).get('review',{}).get('by')}


def report(data):
    lines=['# 视频分析与复核', '', '本报告由同一份 analysis.json 生成。分类是候选；来源未定时不输出确定的“AI 制作”。', '',
           f"镜头：{len(data['shots'])}；待复核/有争议：{len(data['summary']['unresolved_shots'])}。", '']
    for s in data['shots']:
        c,m=s['conclusion'],s['machine']; t=s['source_interval']
        lines += [f"## {s['id']} · {t['start_s']}–{t['end_s']} 秒", '',
                  f"结论：{STATUS_ZH[c['status']]}；来源标签：{c['label'] or '未定'}。", c['reason'],
                  f"机器候选：{m['label']}；分类分数：{m['score']}（非校准概率）；该镜头时长占比：{m['duration_share']:.1%}。", '',
                  '可见事实：'+('；'.join(s['observations']) or '尚未填写，不能从机器结论补造。'),
                  '解释与推测：'+('；'.join(s['interpretations']) or '未填写。'),
                  f"上游复核意见已保存：{s['upstream_review']['stored']}；看图倾向：{s['upstream_review']['preferred_label'] or '未记录'}；是否实际参与上游融合：未由上游暴露。",
                  f"本次独立复核记录：{'已应用' if s['local_review_applied'] else '未应用'}。", '',
                  '### 镜内动作阶段', '']
        if not s['action_events']:
            lines += ['待按源帧/PTS补充；一个镜头不等于只有一个动作。']
        for e in s['action_events']:
            lines += [f"- {e['source_start_s']}–{e['source_end_s']} 秒：{e.get('description','')}；可见性：{e['visibility']}。"]
        lines += ['', '### 图文与素材', '']
        active = [x for x in s['layers'] if x['review_status']!='rejected']
        lines += [f"后期层候选 {len(active)} 项；已排除误报 {len(s['layers'])-len(active)} 项。未经看图复核不认定为字幕/贴纸。"]
        for x in s['layers']:
            lines += [f"- [{x['review_status']}] #{x['index']}: {json.dumps(x['candidate'],ensure_ascii=False)}"]
        if s['layers_review_reason']:lines += ['更正依据：'+s['layers_review_reason']]
        lines += ['', '制作路线：'+str(s['recreation'].get('route') or '待按用户目标选择；不等同于来源分类'),
                  '生成、原片占位和实际成片：尚未执行。', '']
    a=data['audio']; measured=a['measurements']
    lines += ['## 声音', '', f"听审：{a['listening']}；声源：未确认。",
              f"工具人声检测：{measured.get('voice',{}).get('present','unknown')}；配乐检测：{measured.get('music',{}).get('present','unknown')}。未检出不等于不存在。",
              f"音轨分离成功：{a['stems'].get('ok', False)}；瞬态/音效候选：{len(a['sfx_candidates'])}。分离轨名称不证明有人声/配乐，候选也不证明后期添加。",
              a['listening_notes'], '', '## 验收状态', '', json.dumps(data['validation'],ensure_ascii=False,indent=2), '',
              '上游生成单元仅作规划参考，自动执行能力另行核对；不自动采用上游默认模型或上传素材。']
    return '\n'.join(lines)+'\n'


def emit(data, b, sha, dest):
    write(dest/'analysis.json',data)
    write(dest/'review_template.json',review_template(b,sha))
    text=report(data)
    (dest/'report.md').write_text(text,encoding='utf-8')
    body=[]
    for line in text.splitlines():
        escaped=html.escape(line)
        if line.startswith('### '):body.append('<h3>'+html.escape(line[4:])+'</h3>')
        elif line.startswith('## '):body.append('<h2>'+html.escape(line[3:])+'</h2>')
        elif line.startswith('# '):body.append('<h1>'+html.escape(line[2:])+'</h1>')
        elif line:body.append('<p>'+escaped+'</p>')
    (dest/'report.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>视频分析与复核</title><style>body{max-width:1000px;margin:36px auto;padding:0 22px;font:16px/1.7 system-ui;color:#21372a}p{overflow-wrap:anywhere;white-space:pre-wrap}h2{border-top:1px solid #ccc;padding-top:24px}</style><body>'+''.join(body)+'</body></html>',encoding='utf-8')


def import_result(source, out, review_file=None):
    source=Path(source).expanduser().resolve(strict=True)
    b=read(source);sha=digest(source)
    data=normalize(b,sha,source,read(review_file) if review_file else None)
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=False);out.chmod(0o700)
    shutil.copyfile(source,out/'source_breakdown.json')
    if review_file:shutil.copyfile(review_file,out/'applied_review.json')
    emit(data,b,sha,out)
    return data


def executable():
    value=RUNTIME.get('rea_video') or shutil.which('rea-video')
    if value:
        path=Path(value).expanduser()
        if path.is_file() and os.access(path,os.X_OK):return str(path.resolve())
    return None


def analyze(args):
    from check_environment import inspect_environment
    from video_workbench import verify
    source=Path(args.video).expanduser().resolve(strict=True)
    binary=executable()
    if not binary:raise ValueError('rea-video unavailable; use manual frame analysis or install it within authorized scope')
    out=Path(args.out).resolve()
    if out.exists():raise FileExistsError('Output exists; choose a new version')
    checks=inspect_environment(Path.cwd())
    if checks['checks']['ffmpeg']['status']!='pass' or checks['checks']['ffprobe']['status']!='pass':
        raise ValueError('Working ffmpeg and ffprobe are required before rea-video analysis')
    out.mkdir(parents=True);out.chmod(0o700)
    state={'status':'validating','external_vlm_requested':args.vlm,'stems_requested':args.stems}
    write(out/'run.json',state)
    try:
        validation=verify(str(source))
        write(out/'technical_check.json',validation)
        if validation['status']!='pass':raise ValueError('Full decode validation failed')
        command=[binary,'decompose',str(source),'-o',str(out/'raw'),'--vlm' if args.vlm else '--no-vlm']
        if not args.stems:command.append('--no-stems')
        if args.no_ocr:command.append('--no-ocr')
        if args.no_packaging:command.append('--no-packaging')
        state['status']='analyzing';write(out/'run.json',state)
        with (out/'analysis.log').open('w',encoding='utf-8') as log:
            subprocess.run(command,check=True,stdout=log,stderr=subprocess.STDOUT)
            subprocess.run([binary,'review',str(out/'raw')],check=True,stdout=log,stderr=subprocess.STDOUT)
        b=read(out/'raw/breakdown.json');sha=digest(out/'raw/breakdown.json')
        data=normalize(b,sha,out/'raw/breakdown.json')
        data['validation']['technical']=validation['status']
        emit(data,b,sha,out)
        state.update(status='needs_visual_review',normalized_schema=SCHEMA)
    except BaseException as exc:
        state.update(status='incomplete',error_kind=type(exc).__name__)
        raise
    finally:write(out/'run.json',state)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('doctor',help='local preflight; no analysis or network')
    a=sub.add_parser('analyze');a.add_argument('video');a.add_argument('--out',required=True)
    a.add_argument('--stems',action='store_true',help='enable separation; may download model weights')
    a.add_argument('--vlm',action='store_true',help='explicitly enable external analysis; requires existing authorization/configuration')
    a.add_argument('--no-ocr',action='store_true');a.add_argument('--no-packaging',action='store_true')
    i=sub.add_parser('import');i.add_argument('breakdown');i.add_argument('--out',required=True);i.add_argument('--review')
    args=p.parse_args()
    try:
        if args.command=='doctor':
            from check_environment import inspect_environment
            d=inspect_environment(Path.cwd());d['rea_video_executable']=executable()
            print(json.dumps(d,ensure_ascii=False,indent=2))
            return 0 if executable() and d['checks']['ffmpeg']['status']=='pass' and d['checks']['ffprobe']['status']=='pass' else 1
        if args.command=='analyze':analyze(args)
        else:import_result(args.breakdown,args.out,args.review)
        print(json.dumps({'out':str(Path(args.out).resolve()),'report':'report.html','schema':SCHEMA}))
        return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        # Do not echo provider output or environmental credentials.
        print('Analysis bridge failed: '+type(exc).__name__+(' — '+str(exc) if isinstance(exc,ValueError) else ''),file=sys.stderr)
        return 2


if __name__=='__main__':sys.exit(main())
