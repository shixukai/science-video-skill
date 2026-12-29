"""Synthetic declaration fixtures only; they never assert real media acceptance."""
from pathlib import Path
import copy
import importlib.util
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/tests'))
from topic_selection_fixture import attach_topic_selection_fixture, refresh_topic_selection_fixture
import stage_checks as gates
import subject_motion
_cover_spec = importlib.util.spec_from_file_location("bundled_cover_fixture", Path(gates.__file__).resolve().parent / "tests/cover_fixture.py")
_cover_module = importlib.util.module_from_spec(_cover_spec)
_cover_spec.loader.exec_module(_cover_module)
attach_cover_fixture = _cover_module.attach_cover_fixture
_opening_spec = importlib.util.spec_from_file_location('bundled_opening_fixture', Path(gates.__file__).resolve().parent / 'tests/opening_fixture.py')
_opening_module = importlib.util.module_from_spec(_opening_spec)
_opening_spec.loader.exec_module(_opening_module)
attach_opening_fixture = _opening_module.attach_opening_fixture
_execution_spec = importlib.util.spec_from_file_location("bundled_execution_fixture", Path(gates.__file__).resolve().parent / "tests/execution_fixture.py")
_execution_module = importlib.util.module_from_spec(_execution_spec)
_execution_spec.loader.exec_module(_execution_module)
attach_execution_fixture = _execution_module.attach_execution_fixture
refresh_execution_fixture = _execution_module.refresh_execution_fixture

class SyntheticPacket(dict):
 """Keep test workspace out of serialized production data; deepcopy preserves it."""
 pass

def upgrade(data,root,schema='canonical'):
 d=SyntheticPacket(copy.deepcopy(data));root=Path(root);d.fixture_root=root
 d['scope']={'kind':'episode','publication_ready':True}
 d['narration']['status']='ready';d['narration']['language']='zh-CN'
 d['brief']={'audience':'synthetic fixture','one_sentence_answer':'fixture only','must_see_change':'fixture declaration only','out_of_scope':[],'forbidden_misrepresentations':[],'production_class':'R','validation_triggers':[], 'roles':{r:'synthetic software fixture, not an actual reviewer' for r in ('producer','science_editor','director','art_animation','audio_caption','reviewer','publisher')}}
 d['brief'].update(audience_start={'assumed_knowledge':['synthetic assumed premise','known test object','synthetic known premise'],'new_knowledge':['synthetic new premise'],'deferred_knowledge':[]},understanding_targets={goal:'synthetic '+goal for goal in gates.UNDERSTANDING_GOALS},)
 attach_topic_selection_fixture(d)
 (root/'script.txt').write_text('Synthetic test script only')
 d['narration']['script_file']='script.txt';d['narration']['script_sha256']=gates.file_digest(root/'script.txt')
 for i,shot in enumerate(d.get('shots',[])):shot.setdefault('shotbook',{})['narration_exact_text']='Synthetic test script only' if i==0 else ''
 for asset in d.get('assets',[]):
  if asset.get('kind') in ('audio','font'):
   if not asset.get('file'):asset['file']=d['deliverables']['video']
   asset.setdefault('rights',{})['status']='cleared'
   asset['sha256']=gates.file_digest(root/asset['file'])
 audio=next((a for a in d.get('assets',[]) if a.get('id')==d['narration'].get('asset_id')),None)
 if audio:
  d['narration']['audio_sha256']=gates.file_digest(root/audio['file'])
  d['narration']['reuse_record']={'status':'previously_accepted','reference':'synthetic test declaration only, not real acceptance',
                                  'audio_sha256':d['narration']['audio_sha256'],'script_sha256':d['narration']['script_sha256']}
 alignment=d['topic_alignment'];alignment['main_scope_ids']=[x['id'] for x in d['topic']['current']['required_scope']]
 # The technical packet may collapse a paper plan to one synthetic shot. Bind
 # its interest design to that synthetic coverage, never the original media.
 opening=alignment['opening']
 if {'curiosity_gap','viewer_payoff','payoff_steps'} & opening.keys():
  opening.update(curiosity_gap='Synthetic observation question, no actual interest claim',viewer_payoff='Synthetic evidence task, no audience or retention result',payoff_steps=[{'scope_id':c['scope_id'],'shot_ids':c['shot_ids'][:],'contribution':'Synthetic scope evidence task, not actual engagement'} for c in alignment['coverage']])
 steps=[]
 for n,c in enumerate(alignment['coverage']):
  for old in ('explanation_steps','explanation_type'):c.pop(old,None)
  ident='TEST'+str(n);c['causal_steps']=[{'id':ident,'before':'test initial declaration','change':'test change declaration','after':'test final declaration','handoff':'test declared handoff','prerequisites':[{'knowledge':'synthetic assumed premise','source':'audience_prior'}],'shot_ids':c['shot_ids'],'requires_dynamic':True}];steps.append(ident)
 alignment['expression_cards']=[{'id':'CARD'+str(i),'step_ids':[ident],'difficulty':'synthetic relationship difficulty','prerequisites':['synthetic premise already established'],'visual_action':'hold the synthetic anchor and show its connected state change','inferable_outcome':'synthetic test conclusion','misconception':'synthetic possible confusion','boundary':'synthetic simplified model only','uncertain':False} for i,ident in enumerate(steps)]
 qa=d['qa'];sha=qa['reviewed_sha256']['video'];video=d['deliverables']['video']
 attach_cover_fixture(d,root)
 if not any(a.get('kind') in ('real_capture','real_observation') for a in d.get('assets',[])):
  d['assets'].append({'id':'REAL_FIXTURE','kind':'real_capture','source':'synthetic software declaration, not actual footage','creator':'test harness','file':video,'sha256':sha,'rights':{'status':'cleared','evidence':'synthetic test only','scope':'software test only'},'observation':{'source_interval':[0,1],'viewing_reference':'synthetic, not an actual observation'}})
  d['shots'][0]['asset_ids'].append('REAL_FIXTURE')
 board=root/'design-board.svg'
 board.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 80"><rect width="320" height="80" fill="#dceaf4"/><text x="8" y="42">Synthetic software fixture only</text></svg>',encoding='utf-8')
 board_sha=gates.file_digest(board)
 d['design']={'keyframe_scales':{scale:{'file':video,'sha256':sha,'status':'pass','note':'synthetic shape fixture only'} for scale in ('whole_scene','object_midshot','mechanism_closeup')},'comparison_variants':[],'board_reference':board.name,'board_sha256':board_sha,'approval':{'status':'pass','reviewer':'synthetic fixture','actual_feedback_ref':'synthetic data, not actual approval','approved_board_sha256':board_sha,'scope':{'visual_style':True,'named_motion':False,'full_episode':False,'platform_release':False}}}
 for i,asset in enumerate(d.get('assets',[])):
  if asset.get('kind') in ('audio','font'):continue
  if not asset.get('file'):asset['file']=video
  asset['sha256']=gates.file_digest(root/asset['file'])
  asset.setdefault('rights',{})['status']='cleared'
  asset['observation']={'source_interval':[0,1],'viewing_reference':'synthetic only'}
  asset['catalog']={'id':'fixture-'+str(i),'name':'synthetic test asset','category':'fixture','version':'1','stage':'approved','source_file':asset['file'],'sha256':asset['sha256'],'rendered_file':asset['file'],'rendered_sha256':asset['sha256'],'viewBox':[0,0,48,64],'rules':['motion-quality'],'purpose':'software fixture','not_for':'actual publication','scientific_review':{'status':'pass'},'rights':{'status':'cleared'},'approval':{'status':'pass','asset_sha256':asset['sha256'],'evidence_ref':'synthetic only','scope':'test only','reviewer':'fixture','reviewed_at':'2026-01-01'}}

 for name in ('captions','editable_project','audio_stems','source_manifest','post_copy'):
  (root/(name+'.txt')).write_text('Synthetic software fixture only')
  d['deliverables'][name]=name+'.txt';qa['reviewed_sha256'][name]=gates.file_digest(root/(name+'.txt'))
 def viewing(scope):return {'file':video,'sha256':sha,'duration':1.0,'ranges':[[0,1.0]],'method':'continuous_playback','playback_speed':1,'watched':True,'heard':True,'reviewer':'synthetic fixture','capability':'audiovisual playback','reviewed_at':'2026-01-01T00:00:00Z','note':'test only, not actual viewing','scope':scope}
 qa['shotbook']['viewing']=viewing('full_roughcut')
 qa['visual_frames'].update({'failures':[],'viewing':viewing('full_episode'),'independent_of_generation_context':True,'animation':{'status':'pass','reference':'synthetic reference declaration','reference_viewing_note':'test only','scope_note':'test primary chain','viewing':viewing('representative'),'step_ids':steps,'steps':[{'step_id':s,'status':'pass','observed_change':'synthetic declaration','handoff_observed':'synthetic declaration','start':0,'end':1,'representation':'object_state_or_interaction'} for s in steps]}})
 qa['visual_frames']['process_steps']=[{'step_id':s,'status':'pass','evidence':'synthetic current full-episode declaration'} for s in steps]
 qa['visual_frames']['animation']['captions']={'file':d['deliverables']['captions'],'sha256':qa['reviewed_sha256']['captions'],'version':'fixture'}
 qa['visual_frames']['art']={'status':'pass','note':'synthetic only','evidence':'fixture'}
 qa['visual_frames']['motion']={'status':'pass','note':'synthetic only','evidence':'fixture'}
 qa['visual_frames']['finesse']={'status':'pass','target_level':'L3','reference':'fixture scoped reference','reference_note':'software fixture only','media_sha256':sha}
 for dimension,prefix,count in (('static','A',10),('motion','D',8),('integration','I',5)):
  qa['visual_frames']['finesse'][dimension]={'level':'L3','note':'synthetic software fixture only','evidence':'synthetic fixture declaration','criteria':[{'id':prefix+str(i).zfill(2),'status':'pass','note':'synthetic fixture only','evidence':'synthetic fixture declaration'} for i in range(1,count+1)]}
 qa['science']['visual_mechanism']={'status':'pass','note':'synthetic only','evidence':'fixture'}
 qa.setdefault('topic_alignment',{'status':'pass','note':'synthetic only','evidence':'fixture'})
 qa['topic_alignment'].setdefault('note','synthetic only')
 qa['audio'].update({'environments':['headphones','phone_speaker'],'listening':{e:viewing('full_episode') for e in ('headphones','phone_speaker')}})
 for k in ('captions','flicker'):qa[k]={'status':'pass','note':'synthetic declaration','evidence':'test fixture'}
 qa['captions'].update(file=d['deliverables']['captions'],sha256=qa['reviewed_sha256']['captions'],formal_script_sha256=d['narration']['script_sha256'],actual_contrast_checks=[{'time':0,'ratio':4.5,'unrounded':True,'foreground':'fixture white','actual_background':'fixture blue','method':'synthetic measurement only','worst_case_review':'fixture','evidence':{'file':video,'sha256':sha}}],static_checks={'status':'pass','method':'manual','evidence':'synthetic only','covered_checks':['bounds','empty_captions','overlap','formal_text']})
 qa['flicker'].update(designed_flash_limit_checked=True,continuous_review_reference='synthetic only',complex_sequence=False,complex_sequence_reason='synthetic no flash',designed_events=[])
 qa['mobile_preview'].update(phone={'status':'pass','surface':'actual_device','device':'synthetic fixture','app_version':'fixture','checked_at':'2026-01-01','video_sha256':sha,'canvas':[48,64],'overlay_coordinate_space':'video_pixels','actual_overlay_geometry':[{'x':0,'y':0,'width':1,'height':1}],'main_content_visible':True,'captions_visible':True,'audio_checked':True,'screenshot':{'file':video,'sha256':sha}})
 qa['comprehension']['independent_review_reference']='synthetic software declaration'
 for name,gate in (('explanation_logic','G1'),('expression_plan','G2'),('explanation_review','G5'),('expression_review','G5')):
  final=gate=='G5'
  qa[name]={'status':'pass','reviewer':'synthetic '+name+' context, not an actual reviewer','reviewed_at':'2026-01-01T00:00:00Z','note':'synthetic declared internal review only','evidence':'synthetic script/media fixture','reviewed_step_ids':steps[:],'review_scope':'final_export' if final else 'plan'}
  if name.startswith('expression'):qa[name]['expression_card_ids']=[card['id'] for card in alignment['expression_cards']]
  if final:qa[name].update(scope='full_episode',media_sha256=sha,independent_of_generation_context=True,actual_information_only=True)
 presented={'status':'pass','basis':'presented_work_only','reviewer_kind':'agent','visual_review_capable':True,'audio_review_capable':True,'viewing':viewing('full_episode'),'responsibilities':{role:{'status':'pass','reviewer':'synthetic '+role+' context','capability':'audiovisual playback','evidence':'test only'} for role in ('explanation','expression')},'understanding_goals':{goal:{'status':'pass','evidence':'synthetic condition evidence'} for goal in gates.UNDERSTANDING_GOALS},'steps':[{'step_id':step['id'],'status':'pass','start':0,'end':1,'shot_ids':step['shot_ids'],'prerequisites_observed':'synthetic premise','relation_observed':'synthetic relation','derivation_observed':'synthetic derivation','boundary_observed':'synthetic boundary','visual_evidence':'synthetic observation','narration_evidence':'synthetic spoken inference','audio_visual_coherence':'synthetic coherent relation','unpresented_assumptions':[],'referent_evidence':{'object':'synthetic visual mapping'}} for coverage in alignment['coverage'] for step in gates.relation_steps(coverage)]}
 for name in ('explanation_review','expression_review'):
  qa[name].update(copy.deepcopy(presented))
  qa[name].pop('responsibilities',None)
  qa[name]['viewing']['reviewer']=qa[name]['reviewer']
 for row in presented['responsibilities'].values():
  row.update(viewing=dict(viewing('full_episode'),reviewer=row['reviewer']),independent_of_generation_context=True)
 if schema=='coverage':
  qa['comprehension']['logic_review']={'status':'pass','basis':'paper_logic','reviewer':'synthetic','capability':'test only','evidence':'synthetic paper logic'}
  qa['comprehension']['internal_review']=presented
  for name in ('explanation_logic','expression_plan','explanation_review','expression_review'):qa.pop(name)
  alignment.pop('expression_cards')
  d['brief'].update(difficult_step_ids=[],explanation_difficulties=[],no_special_design_reason='synthetic fixture has no specially difficult relation')
 qa['scorecard']={'scores':{k:{'score':4.5,'evidence':'synthetic test only'} for k in ('understanding','art','motion','sound','packaging')},'total':90,'media_sha256':sha}
 qa['release']={'status':'pass','authorization_reference':'synthetic authorization declaration only','authorization_scope':'no actual platform','ai_disclosure_evidence':'test','rights_evidence':'test','covers_exact_bundle':True}
 qa['release']['authorization_status']='pass'
 qa['release']['ai_disclosure']={'status':'pass','contains_generated_content':True,'applicable_platform_controls_checked':True,'platform_declaration_used':True,'required_provenance_preserved':True,'current_rule_reference':'synthetic fixture','declaration_evidence':'synthetic fixture'}
 qa['publication']={'status':'pass','state':'published','readback_matches_bundle':True,'work_id':'synthetic_not_real','actual_published_at':'2026-01-01T00:00:00Z','readback_reference':'synthetic not actual publication'}
 d['presentation_text']={'channels':{surface:{'status':'present' if surface in ('voiceover','caption') else 'absent','note':'synthetic fixture surface declaration only'} for surface in ('frame','caption','voiceover','cover')},'items':[{'id':surface,'surface':surface,'text':(root/filename).read_text(),'purposes':['accessibility' if surface=='caption' else 'mechanism'],'necessity':'synthetic test declaration','removal_loss':'synthetic declared meaning'} for surface,filename in (('voiceover','script.txt'),('caption',d['deliverables']['captions']))],'required_notices':[]}
 d['narration']['delivery_plan']={'mode':'continuous_first','target':{key:'synthetic stable '+key+' target' for key in ('tone','rhythm','speech_rate','loudness')},'segments':[]}
 for i,shot in enumerate(d['shots']):shot.setdefault('shotbook',{}).update(start=i/len(d['shots']),end=(i+1)/len(d['shots']))
 qa['visual_frames']['animation']['shot_intervals']=[{'shot_id':shot['id'],'start':shot['shotbook']['start'],'end':shot['shotbook']['end']} for shot in d['shots']]
 qa['presentation_text']={};qa['audio']['continuity']={}
 for gate,parent in (('G2',qa['shotbook']),('G3',qa['visual_frames']['animation']),('G5',qa['visual_frames'])):
  view=parent['viewing'];channels=('frame','caption','voiceover','cover') if gate=='G5' else ('frame','caption','voiceover')
  qa['presentation_text'][gate]={'status':'pass','media_sha256':view['sha256'],'inventory_sha256':gates.digest(d['presentation_text']),'actual_media_inspected':True,'channel_reviews':{surface:{'status':'pass','item_ids':[surface] if surface in ('voiceover','caption') else [],'observation':'synthetic declaration only','evidence':'test only'} for surface in channels},'protected_notices_review':'synthetic no obligations declared; not actual rights acceptance','sources':{'voiceover':{'file':'script.txt','sha256':d['narration']['script_sha256']},'caption':{'file':d['deliverables']['captions'],'sha256':qa['reviewed_sha256']['captions']}},'cover_files':[{'file':d['deliverables'][key],'sha256':qa['reviewed_sha256'][key]} for key in ('cover_3_4','cover_4_3')],'evidence':'synthetic only; not actual media inspection'}
  shots=d['shots']
  qa['audio']['continuity'][gate]={'status':'pass','media_sha256':view['sha256'],'audio_sha256':d['narration']['audio_sha256'],'plan_sha256':gates.digest(d['narration']['delivery_plan']),'method':'normal_speed_continuous_listening','actually_heard':True,'reviewer':'synthetic software fixture','capability':'audiovisual playback','evidence':'test only','ranges':copy.deepcopy(view['ranges']),'criteria':{key:{'status':'pass','observation':'synthetic declared stable '+key,'evidence':'test only'} for key in ('tone','rhythm','speech_rate','loudness','joins')},'transitions':[{'from_shot':a['id'],'to_shot':b['id'],'at':b['shotbook']['start'],'listen_range':[0,1],'status':'pass','observation':'synthetic declared continuity','evidence':'test only'} for a,b in zip(shots,shots[1:])]}
 # Declarations for compatibility tests only; no perceptual acceptance is made.
 policy=json.loads((Path(gates.__file__).resolve().parents[1]/'config/production-policy.json').read_text())['subject_motion']
 for gate,parent in (('G2',qa['shotbook']),('G3',qa['visual_frames']['animation']),('G5',qa['visual_frames'])):
  v=parent['viewing'];duration=v['duration']
  report=subject_motion.screen(root/v['file'],[{'start':0,'end':duration,'subject':'synthetic fixture','isolation_note':'software fixture only','roi':[0,0,1,1],'masks':[]}],policy['screen'])
  filename='subject-screen-'+gate+'.json';(root/filename).write_text(json.dumps(report))
  parent['subject_motion']={'status':'pass','media_sha256':v['sha256'],'roi_review':'synthetic declaration only; not actual viewing','excluded_motion_review':{k:'synthetic test declaration only' for k in subject_motion.IGNORED},'screen':{'file':filename,'sha256':gates.file_digest(root/filename)},'spans':[{'start':0,'end':duration,'kind':'subject_change','subject':'synthetic test','observation':'software declaration only','narration_relation':'synthetic declaration','evidence':'test only'}],'semantic_units':[{'start':0,'end':duration,'step_ids':steps[:],'spoken_point':'synthetic declaration','progression_observed':'software declaration only','evidence':'test only'}],'longest_no_progress_seconds':0,'screen_resolutions':[]}
 # Workflow-3 synthetic diagnostics exercise current templates without claiming perception.
 for parent in (qa['shotbook'],qa['visual_frames']['animation'],qa['visual_frames']):
  record=parent['subject_motion']
  record['object_result_review']={'status':'pass','media_sha256':record['media_sha256'],'units':[dict({key:unit[key] for key in ('start','end','step_ids')},status='pass',mode='visible_result',subject='synthetic object',overlay_isolation='synthetic complete object ROI without extra overlays',observation='synthetic object state progression; not an actual review',scientific_boundary='synthetic variable boundary; static environment allowed',evidence='synthetic current media times only') for unit in record['semantic_units']]}
 overlay_fixture(d,root)
 attach_execution_fixture(d,root)
 refresh(d)
 return d

def refresh(d):
 refresh_topic_selection_fixture(d)
 if isinstance(d.get('narration',{}).get('reuse_record'),dict):d['narration']['reuse_record']['audio_sha256']=d['narration'].get('audio_sha256')
 qa=d['qa']
 attach_opening_fixture(d,d.fixture_root)
 refresh_execution_fixture(d,d.fixture_root)
 for gate in ('G2','G3','G5'):
  if isinstance(qa.get('presentation_text',{}).get(gate),dict):qa['presentation_text'][gate]['context_sha256']=gates.context_sha256(d,gate)
  if isinstance(qa.get('audio',{}).get('continuity',{}).get(gate),dict):qa['audio']['continuity'][gate].update(context_sha256=gates.context_sha256(d,gate),audio_sha256=d['narration'].get('audio_sha256'),plan_sha256=gates.digest(d['narration'].get('delivery_plan')))
 for gate,parent in (('G2',qa['shotbook']),('G3',qa['visual_frames']['animation']),('G5',qa['visual_frames'])):
  if isinstance(parent.get('subject_motion'),dict):parent['subject_motion']['context_sha256']=gates.context_sha256(d,gate)
 for name,gate in (('logic_review','G1'),('internal_review','G5')):
  if isinstance(qa['comprehension'].get(name),dict):qa['comprehension'][name]['context_sha256']=gates.context_sha256(d,gate)
 qa['visual_frames']['animation']['context_sha256']=gates.context_sha256(d,'G3')
 if isinstance(qa['visual_frames'].get('finesse'),dict):qa['visual_frames']['finesse'].update(context_sha256=gates.context_sha256(d,'G5'),media_sha256=qa['reviewed_sha256']['video'])
 for name,gate in (('explanation_logic','G1'),('expression_plan','G2'),('explanation_review','G5'),('expression_review','G5')):
  if isinstance(qa.get(name),dict):qa[name]['context_sha256']=gates.context_sha256(d,gate)
 qa['visual_frames']['animation']['next_action']='expand'
 qa['gates']={g:{'status':'passed','reviewer':'synthetic fixture','reviewed_at':'2026-01-01T00:00:00Z','scope':'software test only','context_sha256':gates.context_sha256(d,g),'review_refs':list(gates.REQUIRED_REVIEWS[g]),'evidence':[{'file':d['deliverables']['video'],'sha256':qa['reviewed_sha256']['video']}]} for g in gates.GATES}
 for gate,parent in (('G2',qa['shotbook']),('G3',qa['visual_frames']['animation']),('G5',qa['visual_frames'])):
  if isinstance(parent.get('subject_motion'),dict):qa['gates'][gate]['evidence'].append(parent['subject_motion']['screen'])
 if 'explanation_logic' not in qa:
  for record in qa['gates'].values():record['review_refs']=[ref for ref in record['review_refs'] if ref not in ('explanation_logic','expression_plan','explanation_review','expression_review')]
 qa['release']['bundle_sha256']=gates.digest({'deliverables':d['deliverables'],'hashes':qa['reviewed_sha256'],'title':d.get('title'),'description':d.get('description'),'tags':d.get('tags'),'platform':qa['mobile_preview']})
 qa['publication'].update(bundle_sha256=qa['release']['bundle_sha256'],platform=qa['mobile_preview'].get('platform','fixture'),account=qa['mobile_preview'].get('account','fixture'))


def overlay_fixture(d, root):
 """Synthetic bound inventory only, never an actual output inspection."""
 from label_permission_guard import ZONES
 root=Path(root)
 for gate,parent in (('G2',d['qa']['shotbook']),('G3',d['qa']['visual_frames']['animation']),('G5',d['qa']['visual_frames'])):
  r=d['qa']['presentation_text'][gate];view=parent['viewing']
  selected={i for v in r['channel_reviews'].values() for i in v['item_ids']}
  observations=[dict(item_id=i['id'],source_ids=['synthetic-source'],text=i['text'],surface=i['surface'],position=i.get('position','synthetic frame location'),time_range=i.get('time_range',[0,view['duration']]),graphic_sha256=i.get('graphic_sha256')) for i in d['presentation_text']['items'] if i['id'] in selected and i['surface']!='voiceover']
  data={'schema_version':1,'status':'pass','stage':gate,'media_sha256':view['sha256'],'inventory_sha256':gates.digest(d['presentation_text']),'time_range':[0,view['duration']],'method':'actual_output_and_sources','actual_output_inspected':True,'reviewer':'synthetic software fixture, no actual reviewer','observation':'Synthetic structural fixture; no actual perception or source completeness claim','zones':sorted(ZONES),'unknown_overlays':[],'sources':[{'id':'synthetic-source','kind':'caption',**r['sources']['caption']}],'observed':observations,'cover_sha256':[x['sha256'] for x in r['cover_files']]}
  filename='overlay-'+gate+'-'+gates.digest(data)+'.json';(root/filename).write_text(json.dumps(data))
  r['overlay_evidence']={'file':filename,'sha256':gates.file_digest(root/filename)}


def technical_packet(root, plan, checker, *, three_shots=False, prior=False):
 """Build a complete standalone packet for CLI and stage tests. No real approval."""
 import hashlib, subprocess
 def ff(args):
  subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y',*args],check=True)
 ff(['-f','lavfi','-i','color=c=blue:s=1080x1440:r=2','-f','lavfi','-i','anullsrc=r=48000:cl=mono','-t','1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(root/'v.mp4')])
 for name,size in [('p.png','48x64'),('l.png','64x48')]:
  ff(['-f','lavfi','-i',f'color=c=blue:s={size}','-frames:v','1','-threads','1',str(root/name)])
 if three_shots:
  # Both masters use the same voice asset and timebase. Only frame 8 changes.
  frame_filter = "drawbox=0:0:10:10:red:fill:enable='eq(n,8)'" if prior else "null"
  ff(['-f','lavfi','-i','color=c=blue:s=1080x1440:r=10','-f','lavfi','-i','anullsrc=r=48000:cl=mono',
      '-t','1','-vf',frame_filter,'-g','1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(root/'master.mp4')])
 x=copy.deepcopy(plan)
 x['assets']=[{'id':'A1','kind':'simulation','source':'original synthetic software test fixture','creator':'test harness','file':'v.mp4','rights':{'status':'cleared','evidence':'generated in this isolated test; not an episode','scope':'local software tests only'},'disclosure':'synthetic test fixture, not real footage'}]
 x['assets'].append({'id':'VOICE','kind':'audio','source':'synthetic audio-stream fixture, not recorded speech','creator':'test harness','file':'v.mp4','rights':{'status':'cleared','evidence':'generated in this isolated test','scope':'local software tests only'}})
 x['narration']={'language':'zh-CN','status':'ready','voice_type':'synthetic','asset_id':'VOICE','disclosure':'Synthetic test declaration only; not actual spoken narration','series_sample_reference':'software fixture only; no sample was shared'}
 x['shots']=[{'id':'SH1','claim_ids':['C1'],'asset_ids':['A1'],'visual_note':'software fixture only'}]
 x['deliverables']={'video':'v.mp4','cover_3_4':'p.png','cover_4_3':'l.png'}
 x['qa']={k:{'status':'pass','note':'test fixture value; no human visual/science approval claimed'} for k in checker.REVIEW_KEYS}
 if three_shots:x['deliverables']['video']='master.mp4'
 x['qa']['narration']['review_scope']='final_export'
 x['qa']['comprehension']={'status':'editor_reviewed','note':'software fixture declaration only; no real audience understanding verified','audience_feedback_reference':''}
 x['qa']['mobile_preview'].update({'review_scope':'target_platform','surface':'desktop_platform_preview','platform':'synthetic test fixture','account':'no real account or platform accessed'})
 x['qa']['mobile_preview']['reviewed_metadata_sha256']=checker.platform_metadata_sha256(x,x['qa']['mobile_preview'])
 x['qa']['reviewed_sha256']={k:hashlib.sha256((root/f).read_bytes()).hexdigest() for k,f in x['deliverables'].items()}
 for asset in x['assets']:asset['sha256']=hashlib.sha256((root/asset['file']).read_bytes()).hexdigest()
 x['narration']['audio_sha256']=hashlib.sha256((root/'v.mp4').read_bytes()).hexdigest()
 x['shots'][0]['shotbook']={'start':0,'end':1,'subject':'test shape','action':'hold','framing':'wide','claim_support':'fixture only','motion_purpose':'static comparison; no decorative motion','beats':[{'at':0,'trigger_words':'fixture','attention_subject':'test shape','action':'hold'}],'candidates':[{'source':'synthetic fixture','viewing_note':'fixture declaration only','decision_reason':'isolated test input','selected':True,'asset_id':'A1','source_interval':'full'}],'alternatives_note':'one generated fixture for deterministic tests','keyframe_review':{'status':'pass','file':'p.png','sha256':hashlib.sha256((root/'p.png').read_bytes()).hexdigest(),'note':'fixture only, no human review'}}
 x['shots'][0]['shotbook']['visual_logic']={'review_scope':'final_export','orientation':{'applicable':False,'reason':'synthetic solid shape; no handedness or functional structure'},'graphics':[],'no_graphics_reason':'synthetic solid color contains no arrows or leaders'}
 x['qa']['shotbook']={'status':'pass','reviewed_sha256':checker.shotbook_sha256(x),'note':'software fixture declaration only, no actual audiovisual review'}
 for key in ('opening','ending'):x['topic_alignment'][key]['shot_ids']=['SH1']
 for record in x['topic_alignment']['coverage']:record['shot_ids']=['SH1']
 x['qa']['topic_alignment']={'status':'pass','reviewer_role':'independent',**{key:{'status':'pass','note':'synthetic fixture declaration; no media review claimed','evidence':'synthetic fixture only'} for key in ('opening_title','opening_voiceover','coverage','ending')}}
 x['qa']['topic_alignment']['opening_voiceover'].update(review_scope='final_export',heard_question='synthetic question declaration only',heard_answer_route='synthetic answer declaration only')
 x['qa']['topic_alignment']['reviewed_sha256']=checker.topic_review_sha256(x)
 if three_shots:
  x['shots']=[dict(copy.deepcopy(x['shots'][0]),id=f'SH{i+1}') for i in range(3)]
  for i,shot in enumerate(x['shots']):
   shot['shotbook']['beats'][0]['at']=i/3
  x['topic_alignment']['ending']['shot_ids']=['SH3']
  x['topic_alignment']['coverage'][-1]['shot_ids']=['SH2','SH3']
 x=upgrade(x,root)
 x['qa']['shotbook']['reviewed_sha256']=checker.shotbook_sha256(x)
 x['qa']['topic_alignment']['reviewed_sha256']=checker.topic_review_sha256(x)
 return x
