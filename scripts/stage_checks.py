"""Evidence/transition validation only. No perceptual, legal or authorization verdicts."""
import hashlib
from datetime import date
import json
import math
import re
from pathlib import Path
import shutil
import subprocess
import unicodedata
import evidence_scope
from voice_provenance import (active_voice, voice_record, _is_google_flow_tool, _is_google_flow_url, _voice_ref_declared, check_single_generation,
                              check_voice_segments, ready_voice_asset, reuse_subtitles, substantive, voice_source_path)
from task_scope import cover_keys, validate_scope
from subject_motion import validate as validate_subject_motion
from cover_guard import validate_cover_review
from render_gate import check_baseline, validate_final_execution, validate_roughcut_execution, validate_sample_execution
from scene_context_guard import concrete, dependency_id_errors, guarded_visual_sample, sample_required, validate_composite_review, validate_downgrades, validate_background_review
from topic_selection_guard import validate_topic_selection
from connection_guard import validate_connection_review
from feedback_guard import validate_feedback
from opening_alignment_guard import check_opening_plan, validate_opening_review
from opening_hook import validate_opening_hook
from narration_wording import narration_wording_issue, production_disclaimer_issue
from presentation_checks import validate_text_plan, validate_text_review, validate_voice_continuity
from review_impact import evidence_withheld, has_observation

from review_playback import (identity, independent, continuous, available, gate_holds, review_hold, capability_ok, paired_playback, validate_local,
                             validate_scoped_view, review_identity_errors)

AV_VIEWING_METHODS = ('continuous_playback',)
AUDIO_LISTENING_METHODS = AV_VIEWING_METHODS + ('normal_speed_continuous_listening',)

GATES = tuple(f'G{i}' for i in range(1, 8))
REQUIRED_REVIEWS = {
 'G1': ('science', 'explanation_logic'), 'G2': ('shotbook',),
 'G3': ('visual_frames.animation',), 'G4': (),
 'G5': ('science', 'science.visual_mechanism', 'rights', 'topic_alignment', 'visual_frames', 'visual_frames.art', 'visual_frames.motion', 'audio', 'narration', 'covers', 'captions', 'flicker', 'comprehension', 'explanation_review', 'expression_review'),
 'G6': ('mobile_preview', 'release'), 'G7': ('publication',)}

def is_pass_status(value):
 return isinstance(value, str) and value.strip().casefold() in ('pass', 'passed')

RELATION_FIELDS = {
 'causal': ('before', 'change', 'after'),
 'spatial': ('objects_positions', 'constraints', 'reference_frame', 'spatial_relation'),
 'structure_function': ('components', 'organization', 'structure', 'function', 'mechanism_link'),
 'comparison': ('compared_cases', 'controlled_conditions', 'difference', 'inference'),
 'quantitative': ('quantities', 'relationship', 'conditions', 'common_scale', 'denominator', 'sample_scope', 'uncertainty'),
 'probability': ('outcomes', 'distribution', 'interpretation', 'uncertainty', 'common_scale', 'denominator', 'sample_scope'),
 'evidence': ('evidence_basis', 'inference', 'limitations', 'alternative_explanations', 'inference_rule'),
 'propagation': ('carrier', 'path', 'transfer'),
}
VALIDATION_TRIGGERS = {'new_style', 'benchmark', 'new_complex_mechanism', 'major_restructure', 'new_concept', 'major_change', 'routine_sample', 'major_modification'}
EXPRESSION_CRITERIA = {'missing_prerequisites', 'reasoning_gaps', 'relation_visibility', 'ambiguity'}

def obj(x):
 return x if isinstance(x, dict) else {}

def seq(x):
 return x if isinstance(x, list) else []

def text(x):
 return isinstance(x, str) and bool(x.strip())

def narration_language(data):
 language = obj(data.get('narration')).get('language')
 base = language.lower().split('-', 1)[0] if text(language) else None
 if base == 'zh':
  return 'Chinese'
 if base == 'en' and obj(data.get('design')).get('production_route') == 'google_flow':
  return 'English'
 return None

def number(x):
 try:
  return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
 except OverflowError:
  return False


EXPLANATION_TYPES = {
 'causal_process': ('before','change','after','handoff'),
 'spatial_constraint': ('objects_positions','constraints','observer_frame'),
 'structure_function': ('components','organization','function_link'),
 'propagation': ('carrier','path','transfer'),
 'quantity': ('common_scale','denominator','sample_scope','uncertainty'),
 'probability': ('common_scale','denominator','sample_scope','uncertainty','outcomes'),
 'evidence_inference': ('observations','inference_rule','alternative_explanations','limits'),
}
UNDERSTANDING_GOALS = ('answer','relationships','transfer','boundaries')

def relation_steps(coverage):
 """New typed records and legacy causal records share IDs and dependency mapping."""
 coverage=obj(coverage)
 return seq(coverage.get('explanation_steps') if 'explanation_steps' in coverage else coverage.get('causal_steps'))

explanation_steps = relation_steps

def voice_reuse_flags(narration):
 """Return (claimed, valid). A status alone never proves a prior review."""
 reuse=obj(narration.get('reuse_record'))
 if reuse.get('status')!='previously_accepted':return False,False
 reference=reuse.get('reference')
 digest=narration.get('audio_sha256')
 if not text(reference):return True,False
 reference=unicodedata.normalize('NFKC',reference).strip().casefold()
 # A template, a bare review state or a punctuation-only field is not a reference.
 token=re.sub(r'[\W_]+','',reference)
 valid=(concrete(reference) and substantive(reference) and concrete(token) and substantive(token)
        and token not in ('null','notapplicable','notreviewed','unreviewed','blocked','placeholder',
                          'accepted','previouslyaccepted','待听验','待审核','未审核','待确认','已通过')
        and isinstance(digest,str) and bool(re.fullmatch(r'[0-9a-f]{64}',digest))
        and reuse.get('audio_sha256')==digest)
 return True,valid

def voice_source(narration, *, cloud):
 """Choose the sole active synthetic source, or return a blocking diagnostic."""
 single=_voice_ref_declared(narration.get('generation_record'))
 segments=_voice_ref_declared(narration.get('generation_manifest'))
 claimed,valid=voice_reuse_flags(narration)
 if (single and segments) or (not cloud and claimed and (single or segments)):
  return None,'narration: choose exactly one generation manifest, single generation record or accepted reuse'
 if claimed and not valid:
  return None,'narration: existing accepted audio reference/hash required'
 for key in ('generation_record','generation_manifest','postprocess_record'):
  path=obj(narration.get(key)).get('file')
  if text(path) and not voice_source_path(path):
   return None,'narration: '+key+' path missing/unsafe'
 # Google Flow can retain review history, but must supply generation provenance.
 if valid and not cloud:
  if _voice_ref_declared(narration.get('postprocess_record')):
   return None,'narration: postprocess_record requires a generation source, not accepted reuse'
  return 'reuse',None
 if segments:return 'generation_manifest',None
 if single:return 'generation_record',None
 return None,'narration generation record: file path is missing'

def _validate_single_voice_output(checks,narration,generated,cloud,audio_path):
 """Bind one generated take directly or through a current whole-track master."""
 raw=obj(generated.get('output')).get('sha256')
 audio=narration.get('audio_sha256')
 if not text(raw):
  checks.errors.append('narration: generation output hash required')
 ref=narration.get('postprocess_record')
 if not _voice_ref_declared(ref):
  if not text(raw) or raw!=audio:
   checks.errors.append('narration: generated output differs from actual audio')
  return
 try:
  before=len(checks.errors)
  path=checks.evidence(ref,'narration postprocess record')
  if path is None or len(checks.errors)!=before:return
  post=voice_record(path.read_bytes(),ref)
  source,master=obj(post.get('source')),obj(post.get('output'))
  steps=seq(post.get('steps'))
  if not (type(post.get('schema_version')) is int and post['schema_version']==1
          and post.get('status')=='processed' and text(raw) and source.get('sha256')==raw
          and not post.get('sources') and post.get('mode')!='concatenate_full_segments'
          and not _voice_ref_declared(post.get('upstream_record'))
          and text(audio) and master.get('sha256')==audio and steps
          and all(substantive(obj(step).get('tool')) for step in steps)):
   checks.errors.append('narration: postprocess source/output/steps must bind actual audio')
   return
  if cloud and not all(_is_google_flow_tool(step['tool']) for step in steps):
   checks.errors.append('narration: Google Flow voice processing must run in Google Flow without local audio tools')
  # Synthesis paths may be record-relative or digest-only. The mastering tool
  # records episode-relative paths for the preserved take and the actual master.
  checks.voice_evidence(source,'narration postprocess source')
  master_path=checks.voice_evidence(master,'narration postprocess output')
  if master_path and audio_path:
   checks.need(master_path==audio_path,'narration: master must reference the narration asset file')
 except (OSError,ValueError,RuntimeError) as exc:
  checks.errors.append('narration: unsafe or unreadable postprocess record or audio: '+str(exc))

def _ready_voice_path(checks,narration):
 """Never take the first matching asset or trust two matching declarations alone."""
 try:
  audio=ready_voice_asset(checks.data)
 except ValueError as exc:
  checks.need(False,str(exc))
  return
 try:
  script=checks.voice_evidence({'file':narration.get('script_file'),'sha256':narration.get('script_sha256')},'narration script')
  if script:
   issue=production_disclaimer_issue(script.read_text(encoding='utf-8-sig'))
   if issue:checks.need(False,'narration script '+issue)
  before=len(checks.errors)
  path=checks.voice_evidence(audio,'source narration')
  if len(checks.errors)==before:return path
 except (OSError,ValueError,RuntimeError):
  checks.errors.append('narration: unsafe or unreadable source narration')

def validate_ready_voice_source(checks, *, complete=False):
 """Bind a ready working voice before any render; reuse its duration for G2."""
 narration=obj(checks.data.get('narration'))
 if not complete and narration.get('status')!='ready':return
 audio_path=_ready_voice_path(checks,narration)
 _validate_voice_provenance(checks,narration,audio_path)
 if _voice_ref_declared(narration.get('gain_review')):
  import gain_review
  try:
   packet=gain_review.evidence(checks.root,narration['gain_review'])
   gain_review.verify(checks.root,gain_review.read(packet),checks.data)
  except gain_review.INVALID+(RuntimeError,subprocess.SubprocessError) as exc:
   checks.need(False,'narration: invalid gain reuse evidence: '+str(exc))
 if audio_path:return checks.duration(audio_path,require_video=False,label='source narration')

def _validate_voice_provenance(checks,narration,audio_path):
 voice_type=narration.get('voice_type')
 if voice_type not in ('human','synthetic'):
  checks.errors.append('narration: ready narration requires voice_type human or synthetic')
  return
 cloud=obj(checks.data.get('design')).get('production_route')=='google_flow'
 language=narration_language(checks.data)
 if language is None:
  checks.errors.append('narration: unsupported language for this production route')
 if evidence_scope.veto(checks.data) or evidence_scope.veto(narration):
  checks.need(False,'narration: ineligible episode or narration declaration')
  return
 if voice_type=='human':
  if cloud:checks.errors.append('narration: the Google Flow route requires Google Flow-generated voiceover')
  if any(_voice_ref_declared(narration.get(k)) for k in ('generation_manifest','generation_record')):
   checks.errors.append('narration: generation manifest or generation record requires synthetic voice')
  if _voice_ref_declared(narration.get('postprocess_record')):
   checks.errors.append('narration: postprocess_record requires a synthetic generation source')
  return
 if not text(narration.get('disclosure')):
  checks.errors.append('narration: synthetic voice disclosure required')
 source,issue=voice_source(narration,cloud=cloud)
 if issue:
  checks.errors.append(issue)
  return
 try:active_voice(narration,source)
 except ValueError as exc:
  checks.need(False,'narration: '+str(exc))
  return
 if source=='reuse':
  # A historical audio hash alone cannot authorize reuse with a revised script.
  script=narration.get('script_sha256')
  checks.need(isinstance(script,str) and bool(re.fullmatch(r'[0-9a-f]{64}',script))
              and narration['reuse_record'].get('script_sha256')==script,
              'narration: accepted reuse must bind the exact current script_sha256 and audio')
  try:
   ref=reuse_subtitles(checks.data)
   if ref is not None:checks.voice_evidence(ref,'narration accepted subtitles')
  except ValueError as exc:
   checks.need(False,'narration: '+str(exc))
  return
 if source=='generation_manifest':
  errors=check_voice_segments(narration,checks.root,cloud=cloud,cloud_language=language)
  checks.errors.extend(errors)
  if not errors and audio_path:
   # Segment validation already binds this review to the final output file.
   master_path=checks.file_path(narration['source_listen_review']['file'])
   checks.need(master_path==audio_path,'narration: master must reference the narration asset file')
  return
 try:
  before=len(checks.errors)
  path=checks.evidence(narration.get(source),'narration generation record')
  if path and len(checks.errors)==before:
   record=voice_record(path.read_bytes(),narration[source])
   check_single_generation(checks,narration,record,cloud=cloud,language=language)
   if record.get('status')!='generated':
    checks.errors.append('narration: actual generated voice record required')
   else:
    _validate_single_voice_output(checks,narration,record,cloud,audio_path)
 except (OSError,ValueError,RuntimeError) as exc:
  checks.errors.append('narration: unsafe or unreadable voice source: '+str(exc))

def local_repair_scope(data):
 """Narrow chapter-only repair scope; never an episode or release exemption."""
 scope=obj(data.get('scope'))
 return (scope.get('kind')=='local_sample' and scope.get('placement')=='chapter_only'
         and scope.get('publication_ready') is False
         and all(substantive(scope.get(key)) and scope[key].strip().casefold() not in ('unknown','pass','ok','通过','待审','未验','待验','未审','待核') for key in ('parent_episode_id','chapter_id','purpose','delivery_context'))
         and obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation')).get('next_action')=='repair_sample')

def digest(x):
 return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def file_digest(path):
 with path.open('rb') as f:
  return hashlib.file_digest(f,'sha256').hexdigest()


def content_scope(data):
 return {k:v for k,v in obj(data.get('scope')).items() if k!='publication_ready'}

def dependencies(data, representative=False):
 """One typed dependency resolver for evidence checks and immutable context binding."""
 errors=list(dependency_id_errors(data));known={obj(a).get('id') for a in seq(data.get('assets')) if concrete(obj(a).get('id'))}
 def refs(value,label,present=True):
  if not present:return set()
  if not isinstance(value,list) or not all(concrete(i) for i in value):
   errors.append(label+' must be an asset-ID list');return set()
  if len(set(value))!=len(value):errors.append(label+' contains duplicate asset IDs')
  if not set(value)<=known:errors.append(label+' dependency cannot be resolved')
  return set(value)
 design=obj(data.get('design'));animation=obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation'))
 selected={x for x in seq(animation.get('step_ids')) if text(x)}
 selected_shots={i for coverage in seq(obj(data.get('topic_alignment')).get('coverage')) for step in relation_steps(coverage) if text(obj(step).get('id')) and obj(step).get('id') in selected for i in seq(obj(step).get('shot_ids')) if text(i)}
 if representative and guarded_visual_sample(data):
  selected_shots.update(obj(row).get('shot_id') for row in seq(animation.get('shot_intervals')) if text(obj(row).get('shot_id')))
 used=set()
 for shot in seq(data.get('shots')):
  shot=obj(shot);ids=refs(shot.get('asset_ids'),'shot '+str(shot.get('id')))
  if concrete(shot.get('id')) and (not representative or shot.get('id') in selected_shots):used.update(ids)
 voice=obj(data.get('narration')).get('asset_id')
 if text(voice):
  if voice not in known:errors.append('narration dependency cannot be resolved')
  used.add(voice)
 common=refs(design.get('render_asset_ids'),'design.render_asset_ids','render_asset_ids' in design);used.update(common)
 font=design.get('font_asset_id')
 if font is not None:
  if not text(font):errors.append('design.font_asset_id must be a nonempty asset ID')
  elif font not in known:errors.append('design font dependency cannot be resolved')
  else:used.add(font)
 output=data.get('deliverable_asset_ids',{})
 if not isinstance(output,dict):errors.append('deliverable_asset_ids must be an object');output={}
 for key,value in output.items():
  ids=refs(value,'deliverable_asset_ids.'+str(key))
  if not representative or key in ('captions','design'):used.update(ids)
 for scale,frame in obj(design.get('keyframe_scales')).items():
  frame=obj(frame);ids=refs(frame.get('asset_ids'),'three-scale '+scale,'asset_ids' in frame)
  if representative:used.update(ids)
 sample_captions=obj(animation.get('captions'))
 sample_ids=refs(sample_captions.get('asset_ids'),'representative caption assets','asset_ids' in sample_captions)
 if representative:used.update(sample_ids)
 return used,selected_shots,errors

def used_asset_ids(data):
 return dependencies(data)[0]


def shot_plan(value):
 """Keep render/semantic inputs while excluding later review bookkeeping."""
 if isinstance(value,list):return [shot_plan(x) for x in value]
 if not isinstance(value,dict):return value
 return {k:shot_plan(v) for k,v in value.items() if k not in
         ('status','reviewer','reviewed_at','evidence','keyframe_review','render_file','render_sha256','review_scope','checks')}


def context_sha256(data, gate):
 """Version binding at the relevant production scope, not evidence of review."""
 keys=['topic','topic_alignment','sources','claims','brief','scope','series_profile','origin_contract','presentation_text']
 if gate!='G1': keys += ['shots','narration']
 if gate not in ('G1','G2'): keys += ['assets','design']
 if gate in ('G4','G5','G6','G7'): keys += ['deliverables','production_statement']
 if gate in ('G6','G7'): keys += ['title','description','tags']
 result={k:data.get(k) for k in keys}
 # G1 binds meaning and purpose; later gates also bind exact layout and timing.
 # Moving an unchanged label does not invalidate scientific selection/logic.
 if gate=='G1' and isinstance(result.get('presentation_text'),dict):
  inventory=dict(result['presentation_text'])
  # Coverage status/notes are derived bookkeeping, not scientific meaning.
  # validate_text_plan still rejects missing/conflicting/invalid coverage.
  inventory['channels']={surface:{k:v for k,v in obj(channel).items() if k not in ('status','note')}
                         for surface,channel in obj(inventory.get('channels')).items()}
  inventory['items']=[{k:v for k,v in obj(item).items() if k not in ('position','time_range','user_approval','graphic_source','graphic_sha256')} for item in seq(inventory.get('items'))]
  result['presentation_text']=inventory
 if 'delivery_scope' in data:result['delivery_scope']=data['delivery_scope']
 if 'requested_cover_keys' in data:result['requested_cover_keys']=data['requested_cover_keys']
 if gate!='G1' and 'contract_version' in obj(data.get('execution')):
  result['execution_contract_version']=obj(data.get('execution'))['contract_version']
 pictures=obj(obj(data.get("execution")).get("picture_sources"))
 if pictures and gate!='G1':
  phases=('roughcut',) if gate=='G2' else ('roughcut','sample') if gate=='G3' else ('roughcut','sample','full')
  result['picture_sources']={k:pictures[k] for k in phases if k in pictures}
 if data.get("workflow_version") not in (None,2):result["workflow_version"]=data.get("workflow_version")
 if gate=='G1':
  result['viewing_order']=[obj(shot).get('id') for shot in seq(data.get('shots'))]
 if gate in ('G1','G2'):
  design=obj(data.get('design'))
  if 'host_reference' in design:
   result['host_reference']=design['host_reference']
  if 'native_scene_reuse' in design:
   result['native_scene_reuse']=design['native_scene_reuse']
  choice=obj(obj(data.get('design')).get('cinematic_2d_background'))
  if choice:
   result['environment_plan']={k:v for k,v in choice.items() if k!='review'}
   result['production_route']=obj(data.get('design')).get('production_route')
 # Freeze the media actually reviewed at each early audiovisual gate. Review
 # conclusions stay outside the digest so recording them cannot hash itself.
 if gate=='G2':
  viewing=obj(obj(obj(data.get('qa')).get('shotbook')).get('viewing'))
  result['roughcut_media']={k:viewing.get(k) for k in ('file','sha256')}
 if gate=='G3':
  viewing=obj(obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation')).get('viewing'))
  result['representative_media']={k:viewing.get(k) for k in ('file','sha256')}
 if gate not in ('G6','G7'):result['scope']=content_scope(data)
 if gate in ('G4','G5','G6','G7'):result['deliverable_asset_ids']=data.get('deliverable_asset_ids')
 if gate in ('G3','G4','G5','G6','G7'):
  from origin_guard import context_assets as origin_assets
  origin_shots = list(dependencies(data, True)[1]) if gate == 'G3' else [obj(s).get('id') for s in seq(data.get('shots'))]
  result['origin_assets'] = origin_assets(data, origin_shots, final=gate != 'G3', representative=gate == 'G3')
 if gate in ('G4','G5','G6','G7'):result['assets']=[a for a in seq(data.get('assets')) if obj(a).get('id') in used_asset_ids(data)]
 if gate=='G3':
  used,shot_ids,_=dependencies(data,True)
  result['shots']=[shot for shot in seq(data.get('shots')) if obj(shot).get('id') in shot_ids]
  result['assets']=[a for a in seq(data.get('assets')) if obj(a).get('id') in used]
  result['representative_step_ids']=obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation')).get('step_ids')
  result['representative_shot_intervals']=obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation')).get('shot_intervals')
  selection=obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation'))
  if 'selection_mode' in selection:result['representative_selection']={k:selection.get(k) for k in ('selection_mode','expression_card_ids','scope_note')}
 if gate not in ('G1','G2'):
  applications=[row for row in seq(data.get('tool_applications')) if gate!='G3' or set(i for i in seq(obj(row).get('shot_ids')) if text(i)) & shot_ids]
  if applications:result['tool_applications']=applications
 if gate not in ('G1','G2'):
  result['representative_captions']=obj(obj(obj(data.get('qa')).get('visual_frames')).get('animation')).get('captions')
 if gate in ('G4','G5','G6','G7'):
  result['media_hashes']=obj(data.get('qa')).get('reviewed_sha256')
 if gate in ('G5','G6','G7'):
  result['cover_review']=obj(obj(data.get('qa')).get('covers')).get('visual_review')
 if gate in ('G6','G7'):
  result['platform']=obj(data.get('qa')).get('mobile_preview')
 if obj(data.get('execution')).get('contract_version')==2:
  if 'shots' in result:result['shots']=shot_plan(result['shots'])
  if isinstance(result.get('design'),dict):
   result['design']={k:v for k,v in result['design'].items() if k not in ('approval','actual_deviations')}
 return digest(result)

def legacy_failure_sha256(item):
 """Bind the retained original failure, excluding its later closure fields."""
 return digest({k:obj(item).get(k) for k in ('id','scope','note')})


def output_target(data,need,label='formal video'):
 """Optional episode canvas, already bound by the existing design context."""
 design=obj(data.get('design'))
 if 'output' not in design:return None
 target=design['output']
 valid=isinstance(target,dict) and all(type(target.get(k)) is int and target[k]>0 for k in ('width','height'))
 if not need(valid,label+': design.output must contain positive integer width and height'):return None
 width,height=target['width'],target['height']
 need(min(width,height)>=1080,label+': design.output short edge must be at least 1080 pixels')
 return width,height

def validate_output_dimensions(data,stream,need,label='formal video'):
 """Technical dimensions only; no statement about visible detail or quality."""
 target=output_target(data,need,label)
 width,height=obj(stream).get('width'),obj(stream).get('height')
 if not need(all(type(v) is int and v>0 for v in (width,height)),label+': ffprobe pixel dimensions missing/invalid; positive integer width and height required'):return
 min_edge=1080
 need(min(width,height)>=min_edge,f'{label}: actual {width}x{height} is below the {min_edge}-pixel short-edge minimum')
 if target is not None:
  need((width,height)==target,f'{label}: actual {width}x{height} must match design.output {target[0]}x{target[1]} exactly')

class Checks:
 def __init__(self,data,root,*,stored_video=None):
  self.data=data;self.root=Path(root).resolve();self.qa=obj(data.get('qa'));self.errors=[];self.warnings=[];self.cache={}
  self.stored_video=stored_video
  self.local={}
 def need(self,ok,msg):
  if not ok:self.errors.append('stage: '+msg)
  return bool(ok)
 def warn(self,msg):
  self.warnings.append('warning: '+msg)
 def container_passed(self,ref,record):
  if is_pass_status(record.get('status')):return True
  if record.get('status') in (None,'','pending','not_reviewed'):
   if ref in ('shotbook','visual_frames'):
    v=obj(record.get('viewing'))
    v_ok=(is_pass_status(v.get('status'))
          or (v.get('status') in (None,'') and v.get('watched') is True and v.get('heard') is True))
    if v_ok and text(v.get('reviewer')) and text(v.get('note')):
     self.warn(f'qa.{ref}.status is {record.get("status")!r} while child viewing is pass; accepted from child review')
     return True
   elif ref=='audio':
    listening=obj(record.get('listening'))
    if any((is_pass_status(obj(v).get('status')) or (obj(v).get('status') in (None,'') and obj(v).get('heard') is True))
           and text(obj(v).get('reviewer')) and text(obj(v).get('note')) for v in listening.values()):
     self.warn(f'qa.audio.status is {record.get("status")!r} while child listening is pass; accepted from child review')
     return True
  return False
 def audio_duration(self,path):
  cache_key=('audio_duration',path)
  if cache_key in self.cache:return self.cache[cache_key]
  value=None;probe=shutil.which('ffprobe')
  if probe and path and Path(path).is_file():
   try:
    p=subprocess.run([probe,'-v','error','-select_streams','a:0','-show_entries','stream=duration','-of','json',str(path)],capture_output=True,text=True,timeout=60)
    if p.returncode==0:
     streams=seq(obj(json.loads(p.stdout)).get('streams'))
     if streams and streams[0].get('duration') is not None:
      cand=float(streams[0]['duration'])
      if math.isfinite(cand) and cand>0:value=cand
   except (OSError,ValueError,TypeError,OverflowError,subprocess.TimeoutExpired):
    pass
  self.cache[cache_key]=value
  return value
 def record(self,path):
  x=self.qa
  for part in path.split('.'):x=obj(x).get(part)
  if path not in ('explanation_logic','expression_plan','explanation_review','expression_review') or path in self.qa:return obj(x)
  # Existing nested records are aliases of these responsibilities, not extra approvals.
  nested=obj(self.record('comprehension').get('logic_review' if path in ('explanation_logic','expression_plan') else 'internal_review'))
  if not nested:return {}
  result=dict(nested)
  role='expression' if path.startswith('expression') else 'explanation'
  responsibility=obj(obj(nested.get('responsibilities')).get(role))
  if path.endswith('_review'):
   for key in ('reviewer','review_task_id','reviewer_kind','viewing','independent_of_generation_context'):
    if key in responsibility:result[key]=responsibility[key]
  result.setdefault('note',responsibility.get('evidence',nested.get('evidence')))
  result.setdefault('evidence',responsibility.get('evidence'))
  return result
 def file_path(self, name):
  original = Path(name)
  resolved = (self.root / original).resolve()
  if original.is_absolute() or not resolved.is_relative_to(self.root):
   return None
  if self.stored_video and name == self.stored_video.episode_file:
   return self.stored_video.path
  return resolved
 def evidence_digest(self, path):
  if self.stored_video and path == self.stored_video.path:
   return self.stored_video.sha256
  return file_digest(path)
 def evidence(self,r,label):
  r=obj(r);name=r.get('file')
  if not self.need(not evidence_scope.veto(r),label+' ineligible evidence reference'):return None
  if not self.need(text(name),label+' evidence file required'):return None
  p=self.file_path(name)
  if not self.need(p is not None and p.is_file(),label+' evidence path missing/unsafe'):return None
  self.need(r.get('sha256')==self.evidence_digest(p),label+' evidence hash stale')
  return p
 def voice_evidence(self,ref,label):
  """Apply the receipt's episode-relative path contract before resolution."""
  name=obj(ref).get('file')
  if text(name) and not self.need(voice_source_path(name),label+' path missing/unsafe'):return None
  return self.evidence(ref,label)
 def duration(self,path,require_audio=True,require_video=True,label='viewing media',formal_output=False):
  cache_key=(path,require_audio,require_video,formal_output)
  if cache_key in self.cache:return self.cache[cache_key]
  value=None;probe=shutil.which('ffprobe')
  if not self.need(bool(probe),'ffprobe required for actual viewing interval bounds'):return None
  try:
   p=subprocess.run([probe,'-v','error','-show_format','-show_streams','-of','json',str(path)],capture_output=True,text=True,timeout=60)
   meta=obj(json.loads(p.stdout));value=float(obj(meta.get('format')).get('duration',0))
   self.need(p.returncode==0 and math.isfinite(value) and value>0,label+' duration invalid')
   if require_video:
    videos=[obj(s) for s in seq(meta.get('streams')) if obj(s).get('codec_type')=='video']
    if self.need(bool(videos),label+' has no video') and formal_output:
     validate_output_dimensions(self.data,videos[0],self.need,label)
   if require_audio:self.need(any(obj(s).get('codec_type')=='audio' for s in seq(meta.get('streams'))),label+' has no audio')
  except (OSError,ValueError,TypeError,OverflowError,subprocess.TimeoutExpired):self.need(False,label+' unreadable')
  self.cache[cache_key]=value
  return value
 def _listening_environments(self,audio):
  listening=obj(audio.get('listening'))
  raw=audio.get('environments')
  if isinstance(raw,list):
   envs=[]
   for x in raw:
    if text(x) and concrete(x) and substantive(x):
     name=x.strip()
     if name not in envs:envs.append(name)
   return envs
  return [k.strip() for k,v in listening.items() if text(k) and concrete(k) and substantive(k) and isinstance(v,dict)]
 def viewing(self,r,label,scope,final=False,listening_only=False,lane=None):
  r=obj(r);p=self.evidence(r,label)
  for k in ('reviewer','reviewed_at','note'):self.need(text(r.get(k)),label+' '+k+' required')
  self.need(capability_ok(r,audio=listening_only),label+' affirmative playback capability required')
  self.need(concrete(r.get('reviewer')),label+' concrete reviewer required')
  self.need(r.get('scope')==scope,label+' scope mismatch')
  reuse=r.get('method')=='unchanged_reuse' and ('G5' if final else 'G2') in self.local
  if not reuse:
   self.need(not evidence_withheld(r) and has_observation(r.get('note'),record=r),label+' concrete actual inspection note required; placeholders and unreviewed claims do not qualify')
  self.need(available(r,reuse=reuse,audio=listening_only) and independent(self.data,r),label+' independent reviewer and actual uninterrupted perception required')
  if final:self.need(r.get('file')==obj(self.data.get('deliverables')).get('video'),label+' must bind final deliverable')
  gate='G5' if final else 'G2' if scope=='full_roughcut' else None
  if gate in self.local and r.get('method') in ('scoped_recheck','unchanged_reuse'):
   validate_scoped_view(self,gate,r,label,lane,listening_only)
   return r
  allowed_methods=AUDIO_LISTENING_METHODS if listening_only else AV_VIEWING_METHODS
  method=r.get('method')
  self.need(method in allowed_methods,label+' recognized actual inspection method required')
  if method=='continuous_playback':
   self.need(r.get('playback_speed')==1 and not isinstance(r.get('playback_speed'),bool),label+' continuous_playback requires playback_speed=1')
  elif 'playback_speed' in r and r.get('playback_speed') is not None:
   self.need(number(r.get('playback_speed')) and r.get('playback_speed')>0,label+' playback_speed must be a positive finite number when supplied')
  self.need(r.get('heard') is True and (listening_only or r.get('watched') is True),label+' actual viewing and listening required' if not listening_only else label+' actual listening required')
  if listening_only and 'watched' in r:self.need(isinstance(r['watched'],bool),label+' optional watched declaration must be boolean')
  self.need(continuous(r,audio=listening_only),label+' continuous 1x playback required')
  dur=self.duration(p,formal_output=(scope=='representative' or final) and not listening_only) if p else None
  eff_dur=dur
  if p and number(dur):
   adur=self.audio_duration(p)
   if number(adur):
    self.need(dur-adur<=5.001,label+' embedded audio ends before the permitted silent tail')
    if listening_only and 0<=dur-adur<=5.001:eff_dur=adur
  dur_ok=number(r.get('duration')) and number(dur) and (abs(r['duration']-dur)<0.05 or (listening_only and number(eff_dur) and abs(r['duration']-eff_dur)<0.05))
  self.need(dur_ok,label+' duration must match actual file')
  ranges=r.get('ranges');cursor=0
  if self.need(isinstance(ranges,list) and bool(ranges),label+' complete inspection ranges required'):
   self.need(len(ranges)==1,label+' one continuous range required; segmented records are diagnostic only')
   for span in ranges:
    valid=isinstance(span,list) and len(span)==2 and all(number(v) for v in span)
    if self.need(valid,label+' range must contain finite start/end'):
     a,b=span;self.need(0<=a<=cursor and a<b and number(dur) and b<=dur+0.05,label+' range gap/invalid interval');cursor=max(cursor,b)
   min_end=eff_dur if listening_only and number(eff_dur) else dur
   self.need(number(min_end) and cursor>=min_end-0.001,label+' full evidence clip must actually be covered')
  return r
 def causal(self):
  """Validate every promised scope; per-step types and coverage types share IDs."""
  a=obj(self.data.get('topic_alignment'));required={r.get('id') for r in seq(obj(obj(self.data.get('topic')).get('current')).get('required_scope')) if isinstance(r,dict) and text(r.get('id'))}
  mains=a.get('main_scope_ids');valid=isinstance(mains,list) and bool(mains) and all(text(x) for x in mains)
  self.need(valid and len(set(mains))==len(mains) and set(mains)<=required,'primary question main_scope_ids missing/invalid')
  covered=set();steps={};all_ids=[]
  shots={s.get('id') for s in seq(self.data.get('shots')) if isinstance(s,dict) and text(s.get('id'))}
  for c in seq(a.get('coverage')):
   c=obj(c);typed='explanation_steps' in c or 'explanation_type' in c;legacy_type=c.get('explanation_type')
   self.need(not (typed and 'causal_steps' in c),'ambiguous parallel explanation and causal records; use explanation_steps or legacy causal_steps, not two parallel structures')
   if 'explanation_type' in c:self.need(legacy_type in EXPLANATION_TYPES,'unknown or missing explanation_type')
   chain=relation_steps(c);all_ids.extend(obj(step).get('id') for step in chain if text(obj(step).get('id')))
   if not self.need(c.get('scope_id') in required,'explanation scope must match a promised scope'):continue
   if not self.need(bool(chain),'primary explanation structure missing (legacy primary causal chain missing)'):continue
   self.need(c.get('scope_id') not in covered,'duplicate promised explanation scope');covered.add(c['scope_id'])
   for row in chain:
    step=dict(obj(row));ident=step.get('id')
    if not self.need(text(ident) and ident not in steps,'explanation step id missing/duplicate'):continue
    canonical=typed and 'relation_type' in step
    relation=step.get('relation_type') if canonical else 'causal'
    if canonical:
     if self.need(relation in RELATION_FIELDS,ident+' recognized relation_type required'):
      for key in RELATION_FIELDS[relation]:self.need(substantive(step.get(key)),ident+' '+key+' required for '+relation)
     self.need(substantive(step.get('handoff')),ident+' handoff required')
     self.need(isinstance(step.get('key_difficulty'),bool),ident+' key_difficulty declaration required')
    else:
     kind=legacy_type if typed else 'causal_process'
     self.need(kind in EXPLANATION_TYPES,'unknown or missing explanation_type')
     for key in EXPLANATION_TYPES.get(kind,()):self.need(substantive(step.get(key)),ident+' '+key+' required')
    if typed:
     for key in ('key_relation','derivation','boundary'):self.need(substantive(step.get(key)),ident+' '+key+' required')
     mappings=step.get('referent_mappings');self.need(isinstance(mappings,dict) and bool(mappings) and all(substantive(k) and substantive(v) for k,v in mappings.items()),ident+' referent mappings required')
    step.update(_typed=typed,_canonical=canonical,_explanation_type=legacy_type,relation_type=relation,key_difficulty=step.get('key_difficulty',not typed))
    steps[ident]=step
    ids=step.get('shot_ids');self.need(isinstance(ids,list) and bool(ids) and all(text(i) and i in shots and i in seq(c.get('shot_ids')) for i in ids),ident+' shot coverage missing')
    self.need(isinstance(step.get('requires_dynamic'),bool),ident+' requires_dynamic declaration required')
    if step.get('requires_dynamic') is False:self.need(substantive(step.get('still_reason')),ident+' static observation reason required')
  self.need(len(all_ids)==len(set(all_ids)),'explanation/causal step ids must be unique across primary and auxiliary scopes')
  if obj(self.data.get('scope')).get('kind')=='local_sample':
   self.need(local_repair_scope(self.data),'local sample requires explicit chapter-only repair_sample scope')
   self.need(bool(covered) and covered<=required and bool(steps),'local repair explanation coverage must be a nonempty original-scope subset')
   self.need(valid and set(mains)<=covered,'local repair main_scope_ids must belong to actual covered scope')
   omitted=a.get('omitted_scope_ids');valid_omitted=isinstance(omitted,list) and all(text(x) for x in omitted)
   self.need(valid_omitted and len(set(omitted))==len(omitted) and set(omitted)==required-covered,'local repair must declare exact unique omitted scope')
  else:self.need(covered==required and bool(steps),'all promised explanation coverage incomplete')
  self.prerequisites(steps)
  return steps
 def prerequisites(self,steps):
  """Check declared premise references and order, never the truth of a deduction."""
  prior=seq(obj(obj(self.data.get('brief')).get('audience_start')).get('assumed_knowledge'))
  positions={obj(s).get('id'):i for i,s in enumerate(seq(self.data.get('shots'))) if text(obj(s).get('id'))}
  order={ident:i for i,ident in enumerate(steps)}
  def span(step):
   ids=step.get('shot_ids')
   if not isinstance(ids,list) or not ids or not all(text(x) and x in positions for x in ids):return None
   indices=[positions[x] for x in ids]
   return min(indices),max(indices)
  for ident,step in steps.items():
   refs=step.get('prerequisites')
   if not self.need(isinstance(refs,list) and bool(refs),ident+' explicit prerequisites with sources required'):continue
   for ref in refs:
    if not self.need(isinstance(ref,dict) and substantive(ref.get('knowledge')),ident+' explicit prerequisites require knowledge and source; migrate text-only premises'):continue
    source=ref.get('source')
    if source=='audience_prior':
     self.need(not ref.get('step_id') and ref['knowledge'] in prior,ident+' audience premise must match declared assumed_knowledge without a step_id')
    elif source=='step':
     predecessor=ref.get('step_id')
     if not self.need(text(predecessor) and predecessor in steps and predecessor!=ident,ident+' prerequisite step must reference a different known step'):continue
     before=span(steps[predecessor]);after=span(step)
     self.need(before is not None and after is not None and (before[1]<after[0] or (before[1]==after[0] and order[predecessor]<order[ident])),ident+' prerequisite must be established before use in viewing order')
    else:self.need(False,ident+' prerequisite source must be audience_prior or step')
 def narration_sequence(self,path):
  """Check the spoken master and excerpt order. Semantic review remains separate."""
  if path is None:return
  try:master=path.read_text(encoding='utf-8')
  except (OSError,UnicodeError):self.need(False,'narration master script must be readable UTF-8');return
  issue=narration_wording_issue(master)
  if issue:self.need(False,'narration master '+issue)
  excerpts=[]
  for shot in seq(self.data.get('shots')):
   excerpt=obj(obj(shot).get('shotbook')).get('narration_exact_text')
   if self.need(isinstance(excerpt,str),'shot '+str(obj(shot).get('id'))+' narration_exact_text required; use empty text for a silent shot'):excerpts.append(excerpt)
  normalize=lambda value:re.sub(r'\s+','',value)
  self.need(bool(normalize(master)) and normalize(''.join(excerpts))==normalize(master),'shot narration excerpts must reproduce the continuous master script in viewing order')
 def explanation_design(self,steps):
  brief=obj(self.data.get('brief'));start=obj(brief.get('audience_start'))
  for key in ('assumed_knowledge','new_knowledge','deferred_knowledge'):
   values=start.get(key);self.need(isinstance(values,list) and all(substantive(v) for v in values) and (key!='new_knowledge' or bool(values)),'audience_start '+key+' explicit knowledge layer required')
  for goal in UNDERSTANDING_GOALS:self.need(substantive(obj(brief.get('understanding_targets')).get(goal)),goal+' planned understanding target required')
  # A canonical expression design may start at G2; coverage-style aliases retain G1 design.
  if 'expression_cards' not in obj(self.data.get('topic_alignment')) and 'explanation_difficulties' in brief:
   self.expression_cards(steps)
 def expression_cards(self,steps):
  alignment=obj(self.data.get('topic_alignment'));brief=obj(self.data.get('brief'));canonical='expression_cards' in alignment
  cards=alignment.get('expression_cards') if canonical else brief.get('explanation_difficulties')
  if not canonical:
   difficult=brief.get('difficult_step_ids');valid=isinstance(difficult,list) and all(text(i) and i in steps for i in difficult)
   self.need(valid and len(set(difficult))==len(difficult),'explicit difficult_step_ids must be unique known promised steps')
   difficult=set(difficult) if valid else set()
   if not difficult:self.need(substantive(brief.get('no_special_design_reason')),'no difficult steps requires specific no_special_design_reason')
   cards=[dict(obj(card),id=obj(card).get('id','DIFFICULTY'+str(i)),prerequisites=[obj(card).get('necessary_information')],visual_action=obj(card).get('expression_action'),inferable_outcome=obj(card).get('derived_result'),misconception=obj(card).get('misleading_risk'),boundary=obj(card).get('boundary',obj(card).get('misleading_risk')),uncertain=obj(card).get('uncertain',False)) for i,card in enumerate(seq(cards))] if isinstance(cards,list) else cards
  if not self.need(isinstance(cards,list),'expression_cards must explicitly record key difficulties'):return {}
  result={};covered=set()
  for card in cards:
   card=obj(card);ident=card.get('id')
   if not self.need(text(ident) and ident not in result,'expression card id missing/duplicate'):continue
   result[ident]=card
   for key in ('difficulty','visual_action','inferable_outcome','misconception','boundary'):
    self.need(substantive(card.get(key)),ident+' '+key+' required'+(' (derived_result required)' if key=='inferable_outcome' else ''))
   pre=card.get('prerequisites');self.need(isinstance(pre,list) and all(substantive(x) for x in pre),ident+' prerequisites must be an explicit text list')
   ids=card.get('step_ids');valid=isinstance(ids,list) and bool(ids) and all(text(i) and i in steps for i in ids)
   self.need(valid and len(set(ids))==len(ids),ident+' explanation step references missing/invalid')
   if valid:covered.update(ids)
   uncertain=card.get('uncertain');self.need(isinstance(uncertain,bool),ident+' uncertain declaration required')
   if uncertain is True:
    variants=card.get('variants');self.need(isinstance(variants,list) and len(variants)>=2,ident+' uncertain difficulty needs two low-cost expression variants')
    variant_ids=set()
    for variant in seq(variants):
     variant=obj(variant);v=variant.get('id');self.need(text(v) and v not in variant_ids,ident+' variant id missing/duplicate')
     if text(v):variant_ids.add(v)
     self.need(variant.get('low_cost') is True,ident+' variants must be low-cost expression studies')
     for key in ('visual_action','explanation_effect'):self.need(text(variant.get(key)),ident+' variant '+key+' required')
    selection=obj(card.get('selection'))
    self.need(text(selection.get('variant_id')) and selection.get('variant_id') in variant_ids,ident+' selected expression variant missing/invalid')
    self.need(text(selection.get('rationale')),ident+' expression-effect selection rationale required')
    criteria=selection.get('criteria');self.need(isinstance(criteria,list) and bool(criteria) and all(text(x) and x in EXPRESSION_CRITERIA for x in criteria),ident+' selection must compare explanation effects, not decorative preference')
  critical={ident for ident,step in steps.items() if step.get('key_difficulty') is True} if canonical else difficult
  if not canonical:self.need(covered==critical,'identified explanation difficulties lack design cards')
  self.need(critical<=covered,'key difficulty lacks a concrete expression card')
  if canonical and not critical:self.need(substantive(alignment.get('no_key_difficulty_reason')),'no key difficulty needs a reviewed applicability reason')
  return result
 def animation(self,steps,cards=None):
  r=self.record('visual_frames.animation');v=self.viewing(r.get('viewing'),'G3 motion','representative')
  self.need(r.get('status')=='pass','G3 actual motion review required')
  self.evidence(r.get('captions'),'G3 representative captions')
  for k in ('reference','reference_viewing_note','scope_note'):self.need(text(r.get(k)),'G3 '+k+' required')
  self.need(r.get('context_sha256')==context_sha256(self.data,'G3'),'stale animation plan/audio/assets context')
  # Planned representative selection must cover at least one entire primary causal chain.
  selected=r.get('step_ids');valid=isinstance(selected,list) and bool(selected) and all(text(i) and i in steps for i in selected)
  self.need(valid and len(set(selected))==len(selected),'representative step selection invalid')
  mains={x for x in seq(obj(self.data.get('topic_alignment')).get('main_scope_ids')) if text(x)}
  chains=[{obj(s).get('id') for s in relation_steps(c) if text(obj(s).get('id'))} for c in seq(obj(self.data.get('topic_alignment')).get('coverage')) if obj(c).get('scope_id') in mains]
  mode=r.get('selection_mode','full_chain')
  self.need(mode in ('full_chain','risk_relation'),'unknown representative selection_mode')
  if mode=='risk_relation':
   # Select entire already-reviewed expression relationships, not arbitrary
   # interior steps from the episode's much longer primary scope.
   card_ids=r.get('expression_card_ids');cards=obj(cards)
   valid_cards=isinstance(card_ids,list) and bool(card_ids) and all(text(i) and i in cards for i in card_ids)
   self.need(valid_cards and len(set(card_ids))==len(card_ids),'risk relation requires unique existing expression_card_ids')
   relation=set();primary=set().union(*chains) if chains else set()
   for ident in seq(card_ids):
    card=obj(cards.get(ident)) if text(ident) else {}
    ids=seq(card.get('step_ids'));known=bool(ids) and all(text(i) and i in steps for i in ids)
    self.need(known and set(ids)<=primary,'risk relation card must belong completely to primary explanation scope')
    if known:relation.update(ids)
    pre=card.get('prerequisites')
    self.need(isinstance(pre,list) and all(substantive(x) for x in pre),'risk relation card requires actual prerequisites/entry conditions')
    for key in ('difficulty','visual_action','inferable_outcome','misconception','boundary'):
     self.need(substantive(card.get(key)),'risk relation card actual '+key+' required')
   self.need(valid and valid_cards and set(selected)==relation,'risk relation selected steps must exactly cover complete selected expression cards')
   self.need(substantive(r.get('scope_note')) and r['scope_note'].strip().casefold() not in ('pass','ok','true','approved','reviewed','通过','完成'),'risk relation scope_note must explain complete relation, prerequisites and entry/exit joins')
  elif mode=='full_chain':
   self.need(valid and any(chain and chain<=set(selected) for chain in chains),'representative sample must cover a complete primary explanation chain (legacy complete primary causal chain)')
  found=set()
  for e in seq(r.get('steps')):
   e=obj(e);ident=e.get('step_id')
   if not self.need(text(ident) and ident in steps and ident not in found,'unknown/duplicate motion evidence step'):continue
   found.add(ident)
   self.need(e.get('status')=='pass',ident+' motion failed or unreviewed')
   for key in (('observed_relation','derivation_observed') if steps[ident].get('_typed') else ('observed_change','handoff_observed')):self.need(substantive(e.get(key)),ident+' '+key+' required')
   start,end=e.get('start'),e.get('end');self.need(number(start) and number(end) and number(v.get('duration')) and 0<=start<end<=v['duration']+0.05,ident+' motion interval invalid')
   if steps[ident].get('requires_dynamic') is True:self.need(e.get('representation') in ('object_state_or_interaction','relation_demonstration'),ident+' static board/overlay cannot replace required dynamic process')
  self.need(valid and found==set(selected),'selected primary process lacks continuous evidence')
 def failures(self,final):
  visual=self.record('visual_frames');history=visual.get('failures')
  self.need(isinstance(history,list),'visual failure history must be explicit')
  for item in seq(history):
   item=obj(item)
   for key in ('id','scope','note'):self.need(text(item.get(key)),'failure history '+key+' required')
   self.need(item.get('scope') in ('whole_episode','segment','audio','caption','series_style'),'unknown failure scope')
   state=item.get('status');self.need(state in ('open','resolved'),'unknown failure status')
   if state=='open':
    self.need(not final,'known failure blocks full quality/release')
    if item.get('scope') in ('whole_episode','series_style','segment'):
     self.need(visual.get('status')!='pass','local approval cannot overwrite unresolved overall failure')
    elif item.get('scope') in ('audio','caption'):
     affected=self.record('audio' if item['scope']=='audio' else 'captions')
     self.need(affected.get('status')!='pass','unresolved failure cannot be overwritten in its affected dimension')
   if state=='resolved':
    r=obj(item.get('resolution'))
    if r.get('binding_version')==2 and not final:
     self.repair_failure_binding(item,r)
     continue
    self.need(r.get('binding_version') in (None,1,2),'unknown failure resolution binding version')
    if r.get('binding_version')==2:self.repair_failure_binding(item,r,final=True)
    self.need(text(r.get('evidence')),'failure resolution evidence required')
    self.need(r.get('context_sha256')==context_sha256(self.data,'G5') and r.get('sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),'failure resolution stale media/context')
    if item.get('scope') in ('whole_episode','series_style','audio'):
     self.need(r.get('scope')=='full_episode','local approval cannot resolve whole-episode failure')
     if item.get('scope')=='audio':
      audio=self.record('audio');listening=obj(audio.get('listening'))
      envs=self._listening_environments(audio)
      self.need(bool(envs),'audio failure resolution requires at least one actual listening environment')
      for env in envs:
       self.viewing(listening.get(env),'audio failure resolution '+env,'full_episode',final=True,listening_only=True)
      primary=obj(listening.get(envs[0])) if envs else obj(self.record('visual_frames').get('viewing'))
      validate_voice_continuity(self,'G5',primary)
     else:self.viewing(visual.get('viewing'),'failure resolution','full_episode',final=True)
 def repair_failure_binding(self,item,resolution,final=False):
  """Explicitly bridge legacy visual history to the validated current repair.

  A representative repair can release expansion only. Final acceptance still
  requires the final-film binding/viewing below and validate_feedback's retest.
  """
  self.need(resolution.get('legacy_failure_sha256')==legacy_failure_sha256(item),'failure migration must bind retained original failure')
  ident=item.get('feedback_id');rows=[obj(row) for row in seq(self.qa.get('feedback')) if text(ident) and obj(row).get('feedback_id')==ident]
  self.need(len(rows)==1 and resolution.get('feedback_id')==ident,'failure migration requires one explicit linked feedback record')
  row=rows[0] if len(rows)==1 else {}
  self.need(getattr(self,'_feedback_validated',False),'failure migration requires validated current feedback/retest evidence')
  self.need(row.get('status')=='resolved' and row.get('contract_version')==1,'failure migration requires resolved current feedback')
  self.need(any(obj(result).get('status')=='fail' for result in obj(row.get('dimensions')).values()),'failure migration requires original failed dimensions in linked feedback')
  self.need(item.get('scope') in ('whole_episode','series_style','segment') and row.get('scope_kind')==item.get('scope'),'failure migration must preserve original visual failure scope')
  gates=seq(row.get('applies_to_gates'))
  self.need(any(g in GATES and GATES.index(g)<=2 for g in gates if isinstance(g,str)),'failure migration feedback must cover representative gate')
  gate='G5' if final else 'G3'
  current=obj(self.qa.get('reviewed_sha256')).get('video') if final else obj(self.record('visual_frames.animation').get('viewing')).get('sha256')
  self.need(text(resolution.get('evidence')),'failure resolution evidence required')
  self.need(resolution.get('context_sha256')==context_sha256(self.data,gate) and text(current) and resolution.get('sha256')==current,'failure resolution stale media/context')
  self.need(resolution.get('scope')==('full_episode' if final else 'representative_repair'),'failure resolution must declare stage-aware repair scope')
  retests=[]
  for evidence in seq(row.get('retest_evidence')):
   path=self.evidence(evidence,'failure current retest')
   if path:
    try:retests.append(evidence_scope.read_formal(path,evidence))
    except (OSError,ValueError,TypeError):self.need(False,'failure current retest must be readable JSON')
  self.need(bool(retests) and all(
   review.get('media_sha256')==current
   and not evidence_withheld(review)
   and has_observation(review.get('observation'),record=review)
   and continuous(review) and review.get('actual_viewed') is True and review.get('heard') is True
   for review in retests),'failure resolution requires actual media inspection retest of current repair media')
  if final:
   self.need(bool(retests) and all(review.get('scope')=='full_episode' for review in retests),'failure resolution requires current full-film retest, not a sample-only review')
 def asset_catalog(self,steps,representative):
  schema=json.loads((Path(__file__).resolve().parents[1]/'assets/production-asset.schema.json').read_text(encoding='utf-8'))
  owners=json.loads((Path(__file__).resolve().parents[1]/'indexes/rule-owners.json').read_text(encoding='utf-8'))
  # Keep existing catalog references valid without reinstating retired instructions.
  known={rule for owner in owners['owners'] for rule in owner['owns']+owner.get('legacy_catalog_rules',[])}
  used,selected_shots,dependency_errors=dependencies(self.data,representative)
  if any(obj(obj(a).get('origin')).get('category')=='licensed_3d_model' for a in seq(self.data.get('assets'))):
   from origin_guard import selected_assets
   used.update(a.get('id') for a in selected_assets(self.data,selected_shots,final=not representative,representative=representative)
               if obj(a.get('origin')).get('category')=='licensed_3d_model')
  for error in dependency_errors:self.need(False,error)
  seen=set()
  for asset in seq(self.data.get('assets')):
   asset=obj(asset)
   if asset.get('id') not in used:continue
   label='asset '+str(asset.get('id'));record=obj(asset.get('catalog'))
   # Never let a second positive record erase an explicit legacy failure.
   self.need(asset.get('catalog_state') not in ('blocked','deprecated','needs_changes'),label+' legacy asset state blocks use')
   for legacy in ('science','approval'):
    if obj(asset.get(legacy)).get('status') is not None and record:
     inner='scientific_review' if legacy=='science' else 'approval'
     self.need(obj(asset[legacy]).get('status')==obj(record.get(inner)).get('status'),label+' conflicting legacy '+legacy+' state')
    self.need(obj(asset.get(legacy)).get('status') not in ('fail','failed','needs_changes','blocked'),label+' legacy '+legacy+' failure conflicts with approval')
   if record:
    for outer,inner in (('catalog_state','stage'),('editable_source','source_file'),('view_box','viewBox')):
     if outer in asset:self.need(asset[outer]==record.get(inner),label+' conflicting legacy '+outer)
   self.evidence({'file':asset.get('file'),'sha256':asset.get('sha256')},label+' render')
   rights=obj(asset.get('rights'));self.need(rights.get('status')=='cleared',label+' rights not cleared')
   for rr in (rights,obj(record.get('rights'))):
    if rr.get('expires_on'):
     try:self.need(date.fromisoformat(rr['expires_on'])>=date.today(),label+' rights expired')
     except (TypeError,ValueError):self.need(False,label+' rights expiry invalid')
   if record:
    self.need(record.get('stage') not in ('blocked','deprecated','needs_changes'),label+' catalog state blocks use')
    for field in ('scientific_review','approval','rights'):
     status=obj(record.get(field)).get('status')
     self.need(status not in ('fail','needs_changes','blocked','denied','revoked','expired'),label+' explicit catalog '+field+' failure blocks use')
    if obj(record.get('rights')).get('status') is not None:
     self.need(obj(record['rights']).get('status')==rights.get('status'),label+' catalog/asset rights conflict')
   if asset.get('kind') in ('audio','font'):continue
   if asset.get('kind') in ('real_capture','real_observation','screen_recording'):
    path=self.evidence({'file':asset.get('file'),'sha256':asset.get('sha256')},label+' source footage')
    duration=self.duration(path,require_audio=False) if path else None
    observation=obj(asset.get('observation'))
    self.need(text(observation.get('viewing_reference')),label+' actual source footage viewing required')
    span=observation.get('source_interval')
    self.need(isinstance(span,list) and len(span)==2 and all(number(t) for t in span) and number(duration) and 0<=span[0]<span[1]<=duration+.05,label+' actual footage interval required')
    continue
   if not record and obj(asset.get('origin')).get('category')=='licensed_3d_model':
    self.need(asset.get('usage')=='licensed_model_reuse',label+' licensed model reuse scope required')
    science=obj(asset.get('scientific_review'))
    self.need(science.get('status')=='pass' or (science.get('status')=='not_applicable' and text(science.get('reason'))),label+' science review or justified applicability required')
    continue
   if not record:
    self.need(asset.get('usage')=='episode_original',label+' specify original production or reusable catalog')
    self.evidence({'file':asset.get('source_file'),'sha256':asset.get('source_sha256')},label+' editable original source')
    science=obj(asset.get('scientific_review'))
    self.need(science.get('status')=='pass' or (science.get('status')=='not_applicable' and text(science.get('reason'))),label+' science review or justified applicability required')
    continue
   ident=record.get('id');self.need(all(k in record for k in schema['required']),label+' catalog fields missing')
   valid=text(ident) and bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',ident));self.need(valid and ident not in seen,label+' stable catalog id missing/duplicate')
   if valid:seen.add(ident)
   for key in ('name','category','version','purpose','not_for'):self.need(text(record.get(key)),label+' '+key+' required')
   self.need(record.get('stage')=='approved',label+' candidate/blocked/deprecated asset cannot be production-approved')
   box=record.get('viewBox');self.need(isinstance(box,list) and len(box)==4 and all(number(v) for v in box) and box[2]>0 and box[3]>0,label+' valid design coordinates required')
   rules=record.get('rules');self.need(isinstance(rules,list) and bool(rules) and all(text(v) and v in known for v in rules),label+' rules required/unknown')
   self.evidence({'file':record.get('source_file'),'sha256':record.get('sha256')},label+' source')
   self.need(record.get('rendered_file')==asset.get('file') and record.get('rendered_sha256')==asset.get('sha256'),label+' rendered asset version mismatch')
   science=obj(record.get('scientific_review'))
   self.need(science.get('status')=='pass' or (science.get('status')=='not_applicable' and text(science.get('reason'))),label+' science review or justified applicability required')
   self.need(obj(record.get('rights')).get('status')=='cleared',label+' catalog rights not cleared')
   approval=obj(record.get('approval'));self.need(approval.get('status')=='pass' and approval.get('asset_sha256')==record.get('sha256'),label+' approval stale/missing')
   for key in ('evidence_ref','scope','reviewer','reviewed_at'):self.need(text(approval.get(key)),label+' approval '+key+' required')
 def scores(self,policy):
  """Optional submitted diagnostic; numbers never grant a quality verdict."""
  if 'scorecard' not in self.qa:return
  raw=self.qa.get('scorecard');self.need(isinstance(raw,dict),'scorecard must be an object')
  if not isinstance(raw,dict):return
  r=raw;scores=r.get('scores',{})
  self.need(isinstance(scores,dict),'scorecard scores must be an object')
  if not isinstance(scores,dict):return
  # Empty/null template fields are an unperformed diagnostic, not a claim.
  scaffold=all(isinstance(e,dict) and e.get('score') is None and not text(e.get('evidence')) for e in scores.values())
  if scaffold and r.get('total') is None and not text(r.get('media_sha256')):return
  weights=policy['quality']['weights'];total=0
  self.need(set(scores)==set(weights),'scorecard diagnostic dimensions missing/unknown')
  for key,weight in weights.items():
   e=obj(scores.get(key));v=e.get('score')
   ok=number(v) and 0<=v<=5 and v*2==int(v*2)
   self.need(ok,'score '+key+' must be 0..5 in half points')
   if ok:total+=v/5*weight
   self.need(text(e.get('evidence')),'score '+key+' actual evidence required')
  self.need(number(r.get('total')) and abs(r['total']-total)<1e-6,'weighted score total inconsistent')
  current=obj(self.qa.get('reviewed_sha256')).get('video')
  self.need(text(current) and r.get('media_sha256')==current,'scorecard stale media')
  if 'calibration' in r:
   calibration=obj(r.get('calibration'));self.evidence(calibration,'score calibration')
   for key in ('reviewer','rationale','scope'):self.need(text(calibration.get(key)),'score calibration '+key+' required')
 def presented_steps(self,r,steps,viewing):
  records=r.get('steps');seen=set()
  for entry in seq(records):
   entry=obj(entry);ident=entry.get('step_id')
   if not self.need(text(ident) and ident in steps and ident not in seen,'internal review unknown/duplicate step'):continue
   seen.add(ident);step=steps[ident]
   self.need(entry.get('status')=='pass',ident+' internal explanation failed/unreviewed')
   start,end=entry.get('start'),entry.get('end')
   self.need(number(start) and number(end) and number(viewing.get('duration')) and 0<=start<end<=viewing['duration']+.05,ident+' internal actual presentation interval required')
   ids=entry.get('shot_ids');self.need(isinstance(ids,list) and bool(ids) and all(text(i) for i in ids) and set(ids)==set(seq(step.get('shot_ids'))),ident+' internal shot mapping mismatch')
   for key in ('prerequisites_observed','relation_observed','derivation_observed','boundary_observed','visual_evidence','narration_evidence','audio_visual_coherence'):
    self.need(substantive(entry.get(key)),ident+' '+key+' required from actual presentation')
   self.need(entry.get('unpresented_assumptions')==[],ident+' unpresented assumptions block explanation acceptance')
   mapping=entry.get('referent_evidence');self.need(isinstance(mapping,dict) and bool(mapping) and all(substantive(k) and substantive(v) for k,v in mapping.items()),ident+' actual referent evidence required')
   if step.get('_typed'):self.need(set(obj(mapping))==set(obj(step.get('referent_mappings'))),ident+' actual referent mapping incomplete')
  self.need(seen==set(steps),'internal review promised explanation coverage incomplete')
 def internal_review(self,name,gate,steps,cards,final=False):
  canonical=name in self.qa;r=self.record(name);label=name+' internal review'
  if name=='expression_plan':
   status=r.get('status')
   if status in ('fail','failed','needs_changes','blocked','rejected'):
    self.need(False,label+' explicitly failed')
    return
   if not r or status in (None,'','pending','not_reviewed'):
    self.warn('G2 expression_plan paper template omitted/pending (optional; actual roughcut/shotbook review governs)')
    return
   if is_pass_status(status):
    self.need(not evidence_withheld(r) and has_observation(r.get('note'),record=r),label+' concrete actual review note required')
    if r.get('context_sha256') and r.get('context_sha256')!=context_sha256(self.data,gate):
     self.warn(label+' context_sha256 differs (advisory)')
    return
  self.need(is_pass_status(r.get('status')),label+' missing/failed'+(' (actual internal explanation and expression review required)' if final else ' (separate paper logic review required)'))
  if not canonical:
   if not final:
    self.need(r.get('basis')=='paper_logic','G1 separate paper logic review required; it is not media acceptance')
    for key in ('reviewer','capability','evidence'):self.need(substantive(r.get(key)),'G1 logic review '+key+' required')
    self.need(r.get('context_sha256')==context_sha256(self.data,'G1'),'G1 logic review stale context')
    return
   self.need(r.get('basis')=='presented_work_only','internal review must use presented work only, not author knowledge or design notes')
   self.need(r.get('context_sha256')==context_sha256(self.data,'G5'),'internal review stale context')
   for role in ('explanation','expression'):
    role_record=obj(obj(r.get('responsibilities')).get(role))
    self.need(role_record.get('status')=='pass',role+' responsibility review missing/failed')
    for key in ('reviewer','capability','evidence'):self.need(substantive(role_record.get(key)),role+' '+key+' required')
  else:
   for key in ('reviewer','reviewed_at','note','evidence'):self.need(substantive(r.get(key)),label+' '+key+' required')
   if not (final and gate in self.local and obj(r.get('viewing')).get('method')=='unchanged_reuse'):
    self.need(not evidence_withheld(r) and has_observation(r.get('note'),record=r),label+' concrete actual review note required')
   self.need(r.get('context_sha256')==context_sha256(self.data,gate),label+' stale context')
   ids=r.get('reviewed_step_ids');self.need(isinstance(ids,list) and all(text(i) for i in ids) and len(set(ids))==len(ids) and set(ids)==set(steps),label+' complete explanation step review required')
   if name in ('expression_plan','expression_review'):
    ids=r.get('expression_card_ids');self.need(isinstance(ids,list) and all(text(i) for i in ids) and len(set(ids))==len(ids) and set(ids)==set(cards),label+' complete expression card review required')
   if final:
    self.need(r.get('review_scope')=='final_export' and r.get('scope')=='full_episode',label+' current actual full-episode export required')
    self.need(r.get('media_sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),label+' stale final media')
    self.need(r.get('independent_of_generation_context') is True,label+' independent review context required')
    self.need(r.get('actual_information_only') is True,label+' must use only information actually presented by the work')
   else:
    self.need(r.get('review_scope')=='plan',label+' plan review scope required')
    return
  self.need(r.get('reviewer_kind') in ('human','agent'),'internal reviewer kind must be human or capable agent')
  for key in ('visual_review_capable','audio_review_capable'):self.need(r.get(key) is True,'internal '+key+' required')
  lane=name.split('_')[0]
  viewing=self.viewing(r.get('viewing'),'internal '+lane+' review','full_episode',final=True,lane=lane)
  self.need(available(r,reuse=viewing.get('method')=='unchanged_reuse') and paired_playback(r,viewing)
            and independent(self.data,r) and identity(r.get('reviewer'))==identity(viewing.get('reviewer')),
            lane+' independent lane reviewer must match playback identity')
  self.need(r.get('independent_of_generation_context') is True,lane+' independent review context required')
  for goal in UNDERSTANDING_GOALS:
   check=obj(obj(r.get('understanding_goals')).get(goal))
   self.need(check.get('status')=='pass' and substantive(check.get('evidence')),goal+' understanding condition missing/failed')
  self.presented_steps(r,steps,viewing)
 def declared_feedback_score(self,viewer,protocol):
  """Check volunteered score claims; absence of scores never creates a rubric gate."""
  scores=viewer.get('scores');total=viewer.get('total')
  if scores is None and total is None:return
  valid=isinstance(scores,dict) and bool(scores) and all(substantive(k) and number(v) and v>=0 for k,v in scores.items())
  self.need(valid,'declared feedback scores must be a nonempty finite nonnegative score mapping')
  if not valid:return
  computed=sum(scores.values());self.need(number(computed),'declared feedback score total must be finite')
  if total is not None:self.need(number(total) and number(computed) and abs(total-computed)<1e-6,'declared feedback person total inconsistent')
  # A volunteered protocol constrains its own score claims, without establishing pass quotas.
  maxima=obj(protocol).get('item_max')
  if maxima is not None:
   valid=isinstance(maxima,dict) and bool(maxima) and all(substantive(k) and number(v) and v>0 for k,v in maxima.items())
   self.need(valid,'declared feedback protocol item maxima invalid')
   if valid:self.need(set(scores)==set(maxima) and all(v<=maxima.get(k,-1) for k,v in scores.items()),'declared feedback scores conflict with submitted protocol')
 def declared_feedback_misconceptions(self,feedback,viewers):
  """Investigate actual reported errors without inferring a population quality verdict."""
  counts={}
  for person in seq(viewers):
   declared=obj(person).get('core_misconceptions')
   if declared is None:continue
   valid=isinstance(declared,list) and all(substantive(ident) for ident in declared)
   self.need(valid,'actual feedback core_misconceptions must be an explicit text list')
   if valid:
    for ident in set(declared):counts[ident]=counts.get(ident,0)+1
  summary=feedback.get('shared_core_misconceptions')
  if summary is not None:
   expected={ident for ident,count in counts.items() if count>=2}
   valid=isinstance(summary,list) and all(substantive(ident) for ident in summary)
   self.need(valid and len(set(summary))==len(summary) and set(summary)==expected,'shared misconception summary must equal derived repeated IDs')
  if not counts:return
  resolution=obj(feedback.get('misconception_review'))
  self.need(resolution.get('status')=='resolved' and substantive(resolution.get('evidence')) and resolution.get('media_sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),'observed core misconception requires current internal recheck; removing audience thresholds cannot erase known failures')
  self.need(resolution.get('context_sha256')==context_sha256(self.data,'G5'),'observed misconception recheck stale context')
  self.viewing(resolution.get('viewing'),'observed misconception recheck','full_episode',final=True)
 def optional_feedback(self):
  """Feedback may be recorded; no viewer count, score or sampling gate is required."""
  flags=obj(self.data.get('brief')).get('validation_triggers')
  self.need(isinstance(flags,list) and all(text(x) and x in VALIDATION_TRIGGERS for x in flags),'validation triggers must be explicit recognized values')
  r=self.record('comprehension')
  feedback=obj(r.get('optional_audience_feedback') if 'optional_audience_feedback' in r else r.get('cold_view'))
  if r.get('status')=='audience_checked':
   self.need(text(r.get('audience_feedback_reference')),'audience_checked needs an actual audience feedback reference')
   self.need(feedback.get('status')=='pass','audience_checked needs completed actual optional feedback records')
  if 'viewers' in feedback:self.need(isinstance(feedback.get('viewers'),list),'optional feedback viewers must be a list')
  if feedback.get('status')!='pass':
   self.need(not seq(feedback.get('viewers')),'unperformed feedback cannot claim actual viewer records')
   self.need(feedback.get('actual_viewer_count') in (None,0) and feedback.get('population_understanding_rate') is None and feedback.get('population_rate_claimed') in (None,False),'unperformed feedback cannot claim participants or population rate')
   return
  self.need(r.get('status')=='audience_checked','optional actual feedback must be recorded honestly as audience_checked')
  self.need(feedback.get('media_sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),'optional feedback stale media')
  self.need(feedback.get('population_rate_claimed') in (None,False) and feedback.get('population_understanding_rate') is None,'formative feedback cannot establish population understanding rate')
  viewers=feedback.get('viewers');self.need(isinstance(viewers,list) and bool(viewers),'claimed optional feedback needs actual viewer records')
  ids=set()
  for viewer in seq(viewers):
   viewer=obj(viewer);ident=viewer.get('anonymous_id')
   self.need(text(ident) and ident not in ids,'actual feedback viewer ids missing/duplicate')
   if text(ident):ids.add(ident)
   self.need(viewer.get('real_person') is True,'actual feedback real_person required; agents are not viewers')
   self.need(viewer.get('watched_current_version') is True,'actual feedback must concern the recorded current version')
   answers=viewer.get('raw_answers')
   self.need(isinstance(answers,dict) and bool(answers) and all(text(answer) for answer in answers.values()),'actual raw feedback answers required')
   self.declared_feedback_score(viewer,feedback.get('protocol'))
  self.declared_feedback_misconceptions(feedback,viewers)
  if 'actual_viewer_count' in feedback:
   self.need(type(feedback['actual_viewer_count']) is int and feedback['actual_viewer_count']==len(seq(viewers)),'optional actual viewer count inconsistent')
 def cold_view(self,policy):
  if 'optional_audience_feedback' in self.record('comprehension') or ('cold_view' not in self.record('comprehension') and self.record('comprehension').get('status')=='audience_checked'):
   self.optional_feedback();return
  brief=obj(self.data.get('brief'));flags=brief.get('validation_triggers')
  self.need(isinstance(flags,list) and all(text(x) and x in policy['review_triggers'] for x in flags),'validation triggers must be explicit recognized values')
  r=self.record('comprehension');test=obj(r.get('cold_view'));viewers=seq(test.get('viewers'))
  self.need('viewers' not in test or isinstance(test.get('viewers'),list),'optional feedback viewers must be a list')
  submitted=bool(viewers) or test.get('status') in ('pass','completed','fail') or r.get('status')=='audience_checked'
  if not submitted:
   self.need(test.get('status') in (None,'not_conducted','not_requested','pending'),'optional feedback status invalid')
   self.need(test.get('actual_viewer_count') in (None,0) and test.get('passing_viewer_count') in (None,0) and test.get('population_understanding_rate') is None and test.get('population_rate_claimed') in (None,False),'unperformed feedback cannot claim participants or population rate')
   return
  self.need(test.get('status') in ('pass','completed','fail'),'submitted actual feedback completion status required')
  self.need(test.get('population_rate_claimed') is False and test.get('population_understanding_rate') is None,'formative feedback cannot establish population understanding rate')
  self.need(test.get('media_sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),'cold test stale media')
  for key in ('group_id','sampling_plan_reference'):self.need(text(test.get(key)),'cold-test declared group/plan required')
  viewers=seq(test.get('viewers'));self.need(bool(viewers),'submitted feedback requires actual viewers')
  self.need(type(test.get('actual_viewer_count')) is int and test['actual_viewer_count']==len(viewers),'cold-test actual viewer count inconsistent')
  protocol=obj(test.get('protocol'));item_max=protocol.get('item_max',obj(policy.get('cold_view')).get('legacy_item_max',{'topic':1,'causal_chain':2,'visualization_boundary':1,'conclusion':1}))
  valid_protocol=isinstance(item_max,dict) and bool(item_max) and all(substantive(k) and number(v) and v>0 for k,v in item_max.items())
  self.need(valid_protocol,'cold-test protocol item maxima invalid')
  item_max=item_max if valid_protocol else {}
  minimum=protocol.get('individual_min',4);required=protocol.get('required_item','causal_chain');required_score=protocol.get('required_score',2)
  self.need(number(minimum) and 0<=minimum<=sum(item_max.values()) and text(required) and required in item_max and number(required_score) and 0<=required_score<=item_max.get(required,-1),'cold-test protocol invalid')
  ids=set();passing=0;mis={}
  for person in viewers:
   person=obj(person);ident=person.get('anonymous_id')
   self.need(text(ident) and ident not in ids,'real-viewer anonymous ids missing/duplicate')
   if text(ident):ids.add(ident)
   for key in ('real_person','not_in_production','no_relevant_training','first_unprompted_normal_watch','watched_current_version'):self.need(person.get(key) is True,'cold viewer '+key+' required')
   score=obj(person.get('scores'));total=0
   for key,maximum in item_max.items():
    n=score.get(key);valid=number(n) and 0<=n<=maximum
    self.need(valid,'cold-test score invalid')
    if valid:total+=n
    self.need(text(obj(person.get('raw_answers')).get(key)),'actual raw cold-test answer required')
   self.need(number(person.get('total')) and abs(person['total']-total)<1e-6,'cold-test person total inconsistent')
   self.need(text(person.get('scoring_evidence')),'cold-test scoring basis required')
   self.need(number(minimum) and number(required_score) and required in score,'cold-test protocol invalid')
   if number(minimum) and number(required_score) and total>=minimum and number(score.get(required)) and score[required]>=required_score:passing+=1
   misconceptions=person.get('core_misconceptions')
   valid=isinstance(misconceptions,list) and all(text(i) for i in misconceptions)
   self.need(valid,'explicit core_misconceptions list required, empty only when none observed')
   if valid:
    for misconception in set(misconceptions):mis[misconception]=mis.get(misconception,0)+1
  self.need(type(test.get('passing_viewer_count')) is int and test['passing_viewer_count']==passing,'cold-test passing viewer count inconsistent')
  self.need('shared_core_misconceptions' in test,'shared misconception summary must equal derived repeated IDs')
  self.declared_feedback_misconceptions(test,viewers)
 def caption_and_flicker(self,policy):
  caption=self.record('captions')
  self.need(caption.get('file')==obj(self.data.get('deliverables')).get('captions') and caption.get('sha256')==obj(self.qa.get('reviewed_sha256')).get('captions'),'final caption QA must bind current caption file/hash')
  cap_path=self.evidence(caption,'final caption QA')
  if cap_path:
   try:
    from presentation_checks import caption_body,normalized
    body=caption_body(cap_path.read_text(encoding='utf-8-sig'),cap_path.suffix)
    self.need(bool(normalized(body)),'final caption file is empty')
   except (OSError,UnicodeError,ValueError):
    self.need(False,'final caption file unreadable')
  if caption.get('formal_script_sha256') and caption.get('formal_script_sha256')!=obj(self.data.get('narration')).get('script_sha256'):
   self.need(False,'caption formal script hash stale/missing')
  self.need(text(caption.get('note')),'caption actual note required')
  if not text(caption.get('evidence')):
   self.warn('caption evidence note omitted (advisory)')
  checks=caption.get('actual_contrast_checks')
  if checks is not None:
   self.need(isinstance(checks,list),'actual contrast measurements must be a list when supplied')
   for measurement in seq(checks):
    m=obj(measurement);ratio=m.get('ratio')
    self.need(number(ratio) and 1<=ratio<=21 and m.get('unrounded') is True,'unrounded actual contrast measurement required')
    for key in ('foreground','actual_background','method','worst_case_review'):self.need(text(m.get(key)),'contrast '+key+' required')
    self.evidence(m.get('evidence'),'contrast measurement')
    if number(ratio) and ratio<policy['defaults']['text_contrast_min']:
     self.need(text(m.get('calibration_reason')),'contrast below starting target needs actual calibration rationale')
  else:
   self.warn('caption actual_contrast_checks omitted (advisory)')
  static=obj(caption.get('static_checks'))
  if static:
   self.need(is_pass_status(static.get('status')) and text(static.get('evidence')),'caption checks unresolved or missing evidence')
   self.need(static.get('method') in ('automated','manual'),'caption checking method must be actual')
   if not ({'bounds','empty_captions','overlap','formal_text'}<=set(x for x in seq(static.get('covered_checks')) if text(x))):
    self.warn('caption static_checks covered_checks incomplete (advisory)')
  flicker=self.record('flicker')
  self.need(text(flicker.get('note')),'flicker note required')
  if not text(flicker.get('evidence')):
   self.warn('flicker evidence omitted (advisory)')
  if flicker.get('designed_flash_limit_checked') is False:
   self.need(False,'flash design limit not checked')
  if flicker.get('complex_sequence') is True and not text(flicker.get('complex_sequence_assessment')):
   self.need(False,'complex flash assessment required')
  events=flicker.get('designed_events',[])
  if events is not None:
   self.need(isinstance(events,list) and all(number(t) and t>=0 for t in events),'designed flash events must be explicit')
   if isinstance(events,list) and all(number(t) for t in events):
    events=sorted(events)
    self.need(all(events[i+3]-events[i]>1 for i in range(max(0,len(events)-3))),'designed flashes exceed three within a second; count alone never proves safety')
 def platform_and_disclosure(self):
  preview=self.record('mobile_preview');phone=obj(preview.get('phone'))
  self.need(phone.get('status')=='pass' and phone.get('surface')=='actual_device','actual phone readability preview required')
  for key in ('device','app_version','checked_at'):self.need(text(phone.get(key)),'phone '+key+' required')
  self.need(phone.get('video_sha256')==obj(self.qa.get('reviewed_sha256')).get('video'),'phone preview stale video')
  for key in ('main_content_visible','captions_visible','audio_checked'):self.need(phone.get(key) is True,'phone '+key+' must actually be checked')
  geometry=phone.get('actual_overlay_geometry');self.need(isinstance(geometry,list) and bool(geometry),'actual platform overlay geometry required')
  self.need(phone.get('overlay_coordinate_space') in ('video_pixels','screenshot_pixels'),'phone overlay coordinate space required')
  canvas=phone.get('canvas');valid_canvas=isinstance(canvas,list) and len(canvas)==2 and all(number(v) and v>0 for v in canvas)
  self.need(valid_canvas,'phone overlay canvas required')
  for area in seq(geometry):
   area=obj(area);values=[area.get(k) for k in ('x','y','width','height')]
   valid=all(number(v) for v in values)
   self.need(valid,'phone overlay requires finite rectangle geometry')
   if valid:
    x,y,w,h=values;self.need(x>=0 and y>=0 and w>0 and h>0 and valid_canvas and x+w<=canvas[0] and y+h<=canvas[1],'phone overlay rectangle outside declared canvas')
  self.evidence(phone.get('screenshot'),'phone preview screenshot')
  declaration=obj(self.record('release').get('ai_disclosure'))
  self.need(declaration.get('status')=='pass' and isinstance(declaration.get('contains_generated_content'),bool),'AI disclosure applicability/status required')
  synthetic_narration=obj(self.data.get('narration')).get('voice_type')=='synthetic'
  generated=synthetic_narration or any(obj(a).get('kind')=='ai_generated' and obj(a).get('id') in used_asset_ids(self.data) for a in seq(self.data.get('assets')))
  if generated:self.need(declaration.get('contains_generated_content') is True,'known generated content cannot be marked absent')
  if declaration.get('contains_generated_content') is True:
   # Preserve the declaration requirement in records predating the applicability field.
   required=declaration.get('platform_declaration_required',True)
   platform=preview.get('platform')
   destination=platform.strip().casefold() if text(platform) else ''
   if synthetic_narration and destination in (
    'douyin','抖音','toutiao','toutiao video','头条','头条视频','今日头条','今日头条视频',
    'fanqie_novel','fanqie novel','番茄小说','fanqie_video','fanqie video','番茄视频',
    'xiaohongshu','xiao hong shu','小红书',
   ):
    self.need(required is True,'AI-synthesized narration requires a platform declaration for this destination')
   else:
    self.need(isinstance(required,bool),'AI disclosure platform declaration requirement must be verified')
   for key in ('applicable_platform_controls_checked','required_provenance_preserved'):self.need(declaration.get(key) is True,'AI disclosure '+key+' not checked')
   for key in ('current_rule_reference','declaration_evidence'):self.need(text(declaration.get(key)),'AI disclosure '+key+' required')
   if required is True:self.need(declaration.get('platform_declaration_used') is True,'AI disclosure platform_declaration_used not checked')
   if required is False:self.need(text(declaration.get('not_applicable_reason')),'AI disclosure non-applicability reason required')
  else:
   required=declaration.get('platform_declaration_required')
   self.need(required is None or required is False,'AI disclosure requirement conflicts with absence of generated content')
   self.need(text(declaration.get('not_applicable_reason')),'AI disclosure non-applicability reason required')
 def real_anchor_required(self):
  default=json.loads((Path(__file__).resolve().parents[1]/'config/series-profile.json').read_text(encoding='utf-8'))
  profile=default
  valid_profile=True
  if 'series_profile' in self.data:
   ref=obj(self.data.get('series_profile'));path=self.evidence(ref,'project series profile')
   valid_profile=self.need(text(ref.get('scope_reference')),'project profile needs actual project-scope reference') and path is not None
   if path:
    profile=obj(json.loads(path.read_text(encoding='utf-8')))
    valid_profile=self.need(text(profile.get('id')),'project profile id required') and valid_profile
    if profile.get('id')==default['id']:
     valid_profile=self.need(obj(profile.get('medium')).get('real_anchor') in (default['medium']['real_anchor'],'authentic_continuous_video','when_real_footage_selected'),'current series real-video requirement cannot be silently removed') and valid_profile
  mode=obj(profile.get('medium')).get('real_anchor')
  valid_mode=self.need(mode in ('authentic_continuous_video','when_real_footage_selected','not_required','verified_authorized_user_capture_only'),'explicit project real-anchor policy required')
  if not valid_profile or not valid_mode:return True
  if mode=='when_real_footage_selected':
   shots=seq(self.data.get('shots'))
   valid_shots=self.need(bool(shots) and all(obj(s).get('modality') in ('real_footage','ai_generated','controlled_3d','pure_2d') for s in shots),'conditional real-anchor policy requires explicit recognized modality for every shot')
   return not valid_shots or any(obj(s).get('modality')=='real_footage' for s in shots)
  return mode=='authentic_continuous_video'
 def real_anchor(self):
  required=self.real_anchor_required()
  if not required:return
  real_ids={obj(a).get('id') for a in seq(self.data.get('assets')) if obj(a).get('kind') in ('real_capture','real_observation')}
  shot_used={i for shot in seq(self.data.get('shots')) for i in seq(obj(shot).get('asset_ids')) if text(i)}
  self.need(bool(real_ids & shot_used),'selected real-anchor policy requires an actually used real continuous-video anchor; declarations do not prove authenticity')
 def tool_applications(self,expanding=False,current_shots=None):
  if 'tool_applications' not in self.data:return
  rows=self.data['tool_applications']
  self.need(isinstance(rows,list),'tool_applications must be a list of selected items only')
  shots={obj(s).get('id') for s in seq(self.data.get('shots')) if text(obj(s).get('id'))}
  for index,row in enumerate(seq(rows)):
   row=obj(row);label='selected tool '+str(index)
   for key in ('need','selection_reason','source_id'):self.need(text(row.get(key)),label+' '+key+' required')
   mode=row.get('usage_mode');self.need(mode in ('method','runtime'),label+' usage_mode must distinguish method/runtime')
   status=row.get('status');self.need(status in ('planned','applied'),label+' status must be planned/applied')
   ids=row.get('shot_ids');self.need(isinstance(ids,list) and bool(ids) and all(text(i) and i in shots for i in seq(ids)),label+' current shot_ids required')
   if current_shots is not None and not ({i for i in seq(ids) if text(i)} & current_shots):continue
   if status!='applied':
    relevant=current_shots is None or bool({i for i in seq(ids) if text(i)} & current_shots)
    self.need(not(expanding and relevant),label+' planned application cannot support expansion')
    continue
   reference=obj(row.get('read_reference'));version=reference.get('version')
   self.need(text(version) and bool(re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64}|v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?)',version)),label+' fixed read version required')
   files=reference.get('files');self.need(isinstance(files,list) and bool(files) and all(text(f) for f in seq(files)),label+' actually read files required')
   self.evidence(row.get('artifact_evidence'),label+' applied artifact')
   if mode=='runtime':
    self.evidence(row.get('installation_evidence'),label+' installation')
    self.evidence(row.get('execution_evidence'),label+' execution')
 def whole_shot_coverage(self,duration):
  if not number(duration):return
  end=0.0;discontinuity=0.0;shots=seq(self.data.get('shots'))
  self.need(bool(shots),'whole shotbook must not be empty')
  for shot in shots:
   book=obj(obj(shot).get('shotbook'));start,stop=book.get('start'),book.get('end')
   if not self.need(number(start) and number(stop) and 0<=start<stop,'whole shotbook needs valid timed intervals'):continue
   discontinuity+=abs(start-end)
   self.need(discontinuity<=0.05,'whole shotbook contains gap/overlap')
   end=stop
  delta=end-duration
  if delta<-0.05:
   self.need(False,'whole shotbook truncates actual narration duration')
  elif delta>5.05:
   self.need(False,'whole shotbook exceeds actual narration duration by more than 5.0 s; check audio shortage')
  elif delta>0.05:
   self.warn(f'intentional silent visual tail at end of shotbook ({delta:.2f}s beyond audio end)')
 def optional_subject_motion(self,record,viewing,gate,policy,step_ids):
  """Optional diagnostic table (2.9.0): never blocks when omitted; still enforces explicit fails and submitted ROI screens."""
  rec=obj(record)
  status=rec.get('status')
  if status in ('fail','failed','needs_changes','blocked','rejected'):
   self.need(False,gate+' subject motion explicitly failed')
   return
  if not rec or status in (None,'','pending','not_reviewed','not_run'):
   self.warn(gate+' subject_motion diagnostic omitted/pending (optional; actual visual review governs motion quality)')
   return
  if rec.get('screen'):
   validate_subject_motion(self,rec,viewing,gate,policy['subject_motion'],step_ids)
  else:
   self.need(not evidence_withheld(rec),gate+' subject motion withheld evidence')
   self.warn(gate+' subject_motion submitted without ROI screen file (advisory)')
 def expansion_failures(self,expanding):
  if not expanding:return
  self.need(self.record('visual_frames').get('status') not in ('fail','failed','needs_changes','blocked'),
            'known visual failure blocks expansion; overall review is still failed')
  for name in ('visual_frames.art','visual_frames.motion','visual_frames.finesse'):
   self.need(self.record(name).get('status') not in ('fail','failed','needs_changes','blocked'),
             'known visual failure blocks expansion; '+name+' is still failed')
  for dimension in ('static','motion','integration'):
   record=obj(self.record('visual_frames.finesse').get(dimension))
   for criterion in [record]+seq(record.get('criteria')):
    self.need(obj(criterion).get('status') not in ('fail','failed','needs_changes','blocked'),
              'known visual failure blocks expansion; finesse '+dimension+' criterion is still failed')
  for item in seq(self.record('visual_frames').get('failures')):
   item=obj(item)
   self.need(not(item.get('status')=='open'),
             'known visual failure blocks expansion; repair and re-review before extending')
 def validate_gate(self,gate,policy,*,sample):
  """Validate signatures, current references and file bindings for a live or inherited gate."""
  if gate in ('G2','G3','G5'):
   for path in gate_holds(self.qa,gate):
    self.need(False,gate+' active review failure, hold or missing evidence: qa.'+path)
  if gate=='G3' and not sample:return
  r=self.record('gates.'+gate);self.need(is_pass_status(r.get('status')),gate+' not passed; no automatic promotion')
  self.need(not evidence_scope.blocked(r),gate+' ineligible gate record')
  if gate in policy['director_review']['formal_playback']['gates']:
   self.need(independent(self.data,r),gate+' gate reviewer must be independent of production')
  self.need(not review_hold(r),gate+' unresolved gate hold or unreviewed coverage')
  for k in ('reviewer','reviewed_at','scope'):self.need(text(r.get(k)),gate+' '+k+' required')
  self.need(r.get('context_sha256')==context_sha256(self.data,gate),gate+' stale stage context')
  refs=r.get('review_refs');expected={ref for ref in REQUIRED_REVIEWS[gate] if ref not in ('explanation_logic','expression_plan','explanation_review','expression_review') or ref in self.qa}
  if not cover_keys(self.data):expected.discard('covers')
  self.need(isinstance(refs,list) and expected<=set(x for x in seq(refs) if text(x)),gate+' required QA references missing')
  for ref in seq(refs):
   if not text(ref):self.need(False,gate+' invalid QA reference');continue
   if ref=='expression_plan' and not is_pass_status(self.record(ref).get('status')) and self.record(ref).get('status') in (None,'','pending','not_reviewed'):
    continue
   record=self.record(ref)
   self.need(not evidence_scope.blocked(record) and not review_hold(record),gate+' ineligible referenced review: '+ref)
   if ref=='comprehension':
    ok=record.get('status') in ('editor_reviewed','audience_checked')
   else:
    ok=self.container_passed(ref,record)
   self.need(ok,gate+' referenced review not passed: '+ref)
   if ref not in ('release','publication','visual_frames.animation'):
    has_note=text(record.get('note')) or (ref in ('shotbook','visual_frames') and text(obj(record.get('viewing')).get('note')))
    self.need(has_note and (text(record.get('evidence')) or ref in ('shotbook','science','rights','audio','narration','covers','mobile_preview','comprehension','topic_alignment','visual_frames')),gate+' review note/evidence missing: '+ref)
  evidence=r.get('evidence');self.need(isinstance(evidence,list) and bool(evidence),gate+' evidence required')
  for e in seq(evidence):self.evidence(e,gate)
 def run(self,target,policy):
  from picture_guard import required as needs_native_pictures
  from visual_gate import experimental
  self.need(not experimental(self.data) and not experimental(self.data.get("execution")), "experimental material cannot satisfy stage checks")
  if needs_native_pictures(self.data):
   design=obj(self.data.get('design'))
   from host_reference import valid_contract
   self.need(valid_contract(design.get('host_reference')),'G1 requires a frozen host_reference subject, scope and named_variant')
  if target=='G1' and 'native_scene_reuse' in obj(self.data.get('design')):
   import native_scene_reuse,visual_gate
   try:
    native_scene_reuse.planning(self.data,self.root)
   except visual_gate.INVALID as exc:
    self.need(False,'invalid native scene schedule: '+str(exc))
  if target in GATES[2:] or (target=='G2' and needs_native_pictures(self.data)):
   from visual_gate import episode as visual_evidence
   visual_evidence(self)
  if target in GATES[1:] and needs_native_pictures(self.data):
   from realism_guard import validate_realism
   validate_realism(self,[obj(s).get('id') for s in seq(self.data.get('shots'))],'roughcut')
  validate_scope(self)
  validate_topic_selection(self)
  voice_duration=validate_ready_voice_source(self)
  self.errors.extend(check_opening_plan(self.data))
  from origin_guard import validate_origin, validate_origin_plan
  sample = sample_required(self.data)
  origin_all = [obj(shot).get('id') for shot in seq(self.data.get('shots'))]
  validate_origin_plan(self, origin_all, final=GATES.index(target) >= 3)
  if GATES.index(target) >= 1:
   origin_selected = list(dependencies(self.data, True)[1]) if target == 'G3' and sample else origin_all
   validate_origin(self, origin_selected, final=GATES.index(target) >= 3, representative=target == 'G3' and sample)
  n=GATES.index(target);steps=self.causal();self.explanation_design(steps)
  action=self.record('visual_frames.animation').get('next_action')
  if n>=2 and sample:self.need(action in ('expand','repair_sample'),'G3 next_action must explicitly be expand or repair_sample')
  if n>=3 and sample:self.need(action=='expand','G3 repair_sample cannot authorize expansion or delivery')
  if n>=2 and not sample:self.warn('G3 representative sample not applicable; expansion prerequisites only, no sample sign-off')
  expanding=n>=3 or (n>=2 and (not sample or action=='expand'))
  if expanding:
   for key in ('technical','audio','narration','captions','rights'):
    self.need(self.record(key).get('status') not in ('fail','failed','blocked','needs_changes'),key+' failure blocks expansion')
  if n >= 1:
   scoped = [obj(row).get('shot_id') for row in seq(self.record('visual_frames.animation').get('shot_intervals'))]
   validate_downgrades(self, 'episode' if expanding else 'sample', scoped if n==2 and not expanding else None)
   if n == 2 and sample:
    validate_background_review(self, scoped)
   elif n == 3 or n == 2:
    validate_background_review(self)
  self.tool_applications(expanding,dependencies(self.data,True)[1] if n==2 and sample else None);self.expansion_failures(expanding)
  feedback_start=len(self.errors)
  validate_feedback(self,target,expanding)
  self._feedback_validated=len(self.errors)==feedback_start
  text_items=validate_text_plan(self)
  cards=self.expression_cards(steps) if n>=1 else {}
  self.internal_review('explanation_logic','G1',steps,cards)
  if n>=1:self.internal_review('expression_plan','G2',steps,cards)
  brief=obj(self.data.get('brief'))
  for k in ('audience','one_sentence_answer'):self.need(text(brief.get(k)),'brief '+k+' required')
  self.need(substantive(brief.get('must_see_relation',brief.get('must_make_understandable',brief.get('must_see_change')))),'brief must_see_relation required (must_make_understandable and legacy must_see_change accepted)')
  for k in ('out_of_scope','forbidden_misrepresentations'):self.need(isinstance(brief.get(k),list),'brief '+k+' required')
  self.need(brief.get('production_class') in ('R','N','B'),'production class R/N/B required')
  for role in (('producer','science_editor','director','art_animation','audio_caption','reviewer','publisher') if n>=5 else ('producer','science_editor','director','art_animation','audio_caption','reviewer')):self.need(text(obj(brief.get('roles')).get(role)),'responsible '+role+' required')
  for gate in GATES[:n+1]:
   self.validate_gate(gate,policy,sample=sample)
  if n>=1:
   validate_roughcut_execution(self)
   validate_local(self,'G2')
   self.viewing(self.record('shotbook').get('viewing'),'G2 roughcut','full_roughcut')
   self.optional_subject_motion(self.record('shotbook').get('subject_motion'),obj(self.record('shotbook').get('viewing')),'G2',policy,set(steps))
   validate_text_review(self,'G2',obj(self.record('shotbook').get('viewing')),text_items)
   validate_voice_continuity(self,'G2',obj(self.record('shotbook').get('viewing')))
   narration=obj(self.data.get('narration'))
   script_path=self.evidence({'file':narration.get('script_file'),'sha256':narration.get('script_sha256')},'narration script')
   self.narration_sequence(script_path)
   language = narration_language(self.data)
   self.need(narration.get('status')=='ready' and language is not None,
             f"actual ready {language or 'Chinese'} working narration required")
   self.whole_shot_coverage(voice_duration)
  if n>=2 and sample:
   self.animation(steps,cards);self.asset_catalog(steps,representative=True)
   sample_ids=dependencies(self.data,True)[1]
   validate_connection_review(self,'G3',sample_ids)
   animation=self.record('visual_frames.animation')
   if expanding and guarded_visual_sample(self.data):
    validate_sample_execution(self,check_baseline(self))
   validate_composite_review(self,'G3',sample_ids,expanding=expanding)
   self.optional_subject_motion(animation.get('subject_motion'),obj(animation.get('viewing')),'G3',policy,set(x for x in seq(animation.get('step_ids')) if text(x)))
   validate_text_review(self,'G3',obj(animation.get('viewing')),text_items)
   validate_voice_continuity(self,'G3',obj(animation.get('viewing')))
  if n>=2:
   self.failures(final=n>=4)
   if expanding:validate_opening_hook(self,policy,'G3')
   if n>=3:self.asset_catalog(steps,representative=False)
   design=obj(self.data.get('design'));approval=obj(design.get('approval'))
   self.need(is_pass_status(approval.get('status')),'actual design approval missing/failed')
   self.need(obj(approval.get('scope')).get('visual_style') is True,'design approval does not cover visual style')
   self.need(text(approval.get('actual_feedback_ref')) and text(approval.get('reviewer')),'actual style feedback reference and reviewer required')
   board=design.get('board_sha256')
   self.need(text(board) and bool(re.fullmatch('[0-9a-f]{64}',board)) and approval.get('approved_board_sha256')==board,'design approval does not bind current board version')
   self.evidence({'file':design.get('board_reference'),'sha256':board},'G3 design board')
   for scale in (('whole_scene','object_midshot','mechanism_closeup') if sample else ()):
    frame=obj(obj(design.get('keyframe_scales')).get(scale))
    self.need(is_pass_status(frame.get('status')) and text(frame.get('note')), 'G3 '+scale+' actual art review required')
    self.evidence(frame,'G3 '+scale)
   if 'new_style' in seq(brief.get('validation_triggers')):
    variants=seq(design.get('comparison_variants'))
    self.need(len(variants)>=2 or substantive(design.get('single_direction_reason')),'new style needs comparable variants or a documented already-selected direction')
    for variant in variants:
     variant=obj(variant)
     self.evidence(variant,'style comparison')
     self.need(text(variant.get('comparison_note')) and variant.get('same_fact_voice_chain') is True,'style variants need same fact/voice/chain comparison')
  if n>=3:
   self.need(obj(self.data.get('scope')).get('kind')=='episode','complete candidate/quality gates require episode scope')
   for key in ('video','captions','editable_project','audio_stems','source_manifest'):
    self.evidence({'file':obj(self.data.get('deliverables')).get(key),'sha256':obj(self.qa.get('reviewed_sha256')).get(key)},'G4 '+key)
  if n>=4:
   validate_final_execution(self)
   validate_local(self,'G5')
   validate_connection_review(self,'G5',[obj(s).get('id') for s in seq(self.data.get('shots'))])
   validate_composite_review(self,'G5',[obj(s).get('id') for s in seq(self.data.get('shots'))])
   if cover_keys(self.data):validate_cover_review(self)
   validate_opening_review(self)
   validate_opening_hook(self,policy,'G5')
   self.viewing(self.record('visual_frames').get('viewing'),'G5 complete viewing','full_episode',final=True)
   self.optional_subject_motion(self.record('visual_frames').get('subject_motion'),obj(self.record('visual_frames').get('viewing')),'G5',policy,set(steps))
   validate_text_review(self,'G5',obj(self.record('visual_frames').get('viewing')),text_items)
   validate_voice_continuity(self,'G5',obj(self.record('visual_frames').get('viewing')))
   self.need(self.record('visual_frames').get('independent_of_generation_context') is True,'independent review context required; not proof of human perception')
   audio=self.record('audio');listening=obj(audio.get('listening'))
   envs=self._listening_environments(audio)
   min_envs=policy['listening'].get('min_actual_environments',1)
   req_envs=[x for x in seq(policy['listening'].get('required_environments')) if text(x)]
   self.need(len(envs)>=min_envs and set(req_envs)<=set(envs),'at least one actual listening environment required')
   for env in envs:
    self.viewing(listening.get(env),'G5 '+env,'full_episode',final=True,listening_only=True)
   full_steps=self.record('visual_frames').get('process_steps')
   seen=set()
   for e in seq(full_steps):
    e=obj(e);ident=e.get('step_id')
    self.need(text(ident) and ident in steps and ident not in seen,'G5 invalid/duplicate process step')
    if text(ident):seen.add(ident)
    self.need(e.get('status')=='pass' and text(e.get('evidence')),'G5 actual process evidence required')
   self.need(seen==set(steps),'G5 full primary explanation evidence incomplete (legacy full primary causal chain evidence incomplete)')
   for error in review_identity_errors(self.qa):self.need(False,error)
   self.real_anchor()
   self.caption_and_flicker(policy);self.scores(policy);self.internal_review('explanation_review','G5',steps,cards,final=True);self.internal_review('expression_review','G5',steps,cards,final=True);self.cold_view(policy)
  if n>=5:
   self.need(self.data.get('delivery_scope','release_package')=='release_package','publish_ready requires a release_package scope; local delivery grants no platform authority')
   self.need(obj(self.data.get('scope')).get('kind')=='episode' and obj(self.data.get('scope')).get('publication_ready') is True,'release requires a complete episode explicitly ready for publication')
   self.platform_and_disclosure()
   self.evidence({'file':obj(self.data.get('deliverables')).get('post_copy'),'sha256':obj(self.qa.get('reviewed_sha256')).get('post_copy')},'release independent post copy')
   r=self.record('release');self.need(r.get('authorization_status')=='pass','release authorization status must be independently verified')
   self.need(r.get('bundle_sha256')==digest({'deliverables':self.data.get('deliverables'),'hashes':self.qa.get('reviewed_sha256'),'title':self.data.get('title'),'description':self.data.get('description'),'tags':self.data.get('tags'),'platform':self.record('mobile_preview')}),'release approval stale bundle')
   for key in ('authorization_reference','authorization_scope','ai_disclosure_evidence','rights_evidence'):self.need(text(r.get(key)),'release '+key+' required')
   self.need(r.get('covers_exact_bundle') is True,'release authorization does not cover exact bundle')
  if n>=6:
   p=self.record('publication');self.need(p.get('state')=='published' and p.get('readback_matches_bundle') is True,'publication not confirmed by matching readback')
   self.need(text(p.get('work_id')) or text(p.get('url')),'publication work ID or permalink required')
   for key in ('actual_published_at','readback_reference'):self.need(text(p.get(key)),'publication '+key+' required')
   self.need(p.get('bundle_sha256')==self.record('release').get('bundle_sha256'),'publication readback bundle mismatch')
   for key in ('platform','account'):self.need(text(p.get(key)) and p.get(key)==self.record('mobile_preview').get(key),'publication readback destination mismatch')
  return self.errors

def check_stage_with_warnings(data,root,target,*,stored_video=None):
 try:
  policy=json.loads((Path(__file__).resolve().parents[1]/'config/production-policy.json').read_text(encoding='utf-8'))
  checks=Checks(data,root,stored_video=stored_video)
  errors=checks.run(target,policy)
  return errors,checks.warnings
 except (KeyError, TypeError, ValueError, OSError) as exc:
  return ['stage: malformed or missing required evidence/policy: '+str(exc)],[]

def check_stage(data,root,target,*,stored_video=None):
 return check_stage_with_warnings(data,root,target,stored_video=stored_video)[0]

def semantic_warnings(data):
 """Timing offsets trigger review, never an automatic artistic/semantic failure."""
 warnings=[]
 for shot in seq(data.get('shots')):
  for event in seq(obj(obj(shot).get('shotbook')).get('semantic_events')):
   event=obj(event);a=event.get('audio_time_ms');v=event.get('visual_time_ms')
   if number(a) and number(v) and abs(a-v)>150:
    warnings.append('Semantic offset >150ms: '+str(obj(shot).get('id'))+' / '+str(event.get('label'))+'; review actual scene and record any intentional anticipation/reaction')
 return warnings
