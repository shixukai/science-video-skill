"""Fabricated software fixture. Never use as real topic/source/interest evidence."""
from topic_selection_guard import selection_context_sha256


def synthetic_engineering_reach():
    return {
        'audience': 'general_public',
        'familiar_situation': 'Synthetic queue with uneven gaps',
        'tracked_subject': 'The marked middle carrier',
        'visible_difference': 'The carrier has space ahead while its follower closes in',
        'decisive_frame': 'The moving guide takes over earlier on the delayed run',
        'source': 'evidence:synthetic-lay-observation',
        'inspected_at': 'Synthetic observation log, entry 2',
    }


def synthetic_editorial_screen(question="Synthetic topic question"):
    """Synthetic structural test data only. Never a real editorial claim."""
    return {
        'everyday_incident':'Synthetic observation of a repeated jam',
        'incident_source':'evidence:synthetic-incident',
        'daily_reach':{
            'audience':'general_public', 'frequency':'most_days',
            'routine':'Synthetic shared routine',
            'basis':'Synthetic recurrence across different households',
            'source':'evidence:synthetic-daily-observations', 'inspected_at':'Synthetic record B'},
        'expected_result':'Synthetic expectation of uniform behavior',
        'visible_test':'Synthetic one-variable trial changes the outcome',
        'first_explanation':'Synthetic initial cause',
        'unresolved_result':'Synthetic counterexample at identical load',
        'causal_link':'Synthetic geometry alters the resulting moment',
        'single_reveal_sufficient':False,
        'independent_review': {'proposer_id': 'synthetic-author',
         'audience': {'agent_id': 'synthetic-viewer',
                      'reply_ref': 'evidence:synthetic-viewer-reply',
                      'question': question,
                      'verdict': 'pass',
                      'title_only': True,
                      'scene': 'Two carriers approach a transfer',
                      'curiosity': 'Why does only the second carrier jam?',
                      'swipe_reason': 'An ordinary queue looks predictable'},
         'technical': {'agent_id': 'synthetic-engineer',
                       'reply_ref': 'evidence:synthetic-engineer-reply',
                       'question': question,
                       'verdict': 'pass',
                       'strongest_answer': 'Synthetic initial cause',
                       'settles_question': False,
                       'failed_prediction': 'Equal loads should produce identical '
                                            'travel',
                       'observation': 'Only the later carrier stalls',
                       'interaction': 'Feed timing shifts the contact point and '
                                      'changes the compensating torque'}},
        'depth_review':{
            'question':question, 'disqualifiers':[],
            'everyday_change':'Synthetic change of normal operating conditions',
            'dependencies':[
                {'mechanism':'Synthetic feed synchronization','loss_if_removed':'Synthetic overlap at entry',
                 'source':'evidence:synthetic-test','inspected_at':'Figure A'},
                {'mechanism':'Synthetic load compensation','loss_if_removed':'Synthetic stall under load',
                 'source':'evidence:synthetic-test','inspected_at':'Figure B'}]},
        'new_judgment':'Synthetic discriminating prediction',
        'strongest_objection':'Synthetic familiar subject',
        'why_it_survives':'Synthetic contrary outcome inspected',
        'checked_on':'2025-01-02',
        'queries':['synthetic symptom','synthetic mechanism'],
        'surfaces':['synthetic board','synthetic archive'],
        'coverage_limits':'Synthetic, no actual platform data',
        'comparisons':[
            {'source':f'https://example.org/work-{k}', 'inspected_at':f'00:0{k}',
             'answer':f'Synthetic answer {k}', 'visible_proof':f'Synthetic control {k}',
             'remaining_gap':f'Synthetic unanswered condition {k}', 'same_payoff':False}
            for k in (1,2)]
    }


def synthetic_series_check(topic, question, mechanisms):
    """Mirror a complete check-duplicate result without a real archive path."""
    return {"status":"clear", "duplicate":False, "editorial_exclusion":None,
            "index_path":"synthetic-index.md", "index_exists":True, "index_count":1,
            "candidate":{"topic":topic, "title":question, "mechanisms":"、".join(mechanisms),
                         "query":"", "slug":""}, "matches":[], "warnings":[]}


def attach_topic_selection_fixture(data):
    brief=data.setdefault('brief',{});brief.setdefault('audience','Synthetic ordinary adult fixture')
    prior=brief.setdefault('audience_start',{})
    if not prior.get('assumed_knowledge'): prior['assumed_knowledge']=['Synthetic prior knowledge, no real audience research']
    if not brief.get('one_sentence_answer'): brief['one_sentence_answer']='Synthetic answer, no scientific claim'
    targets=brief.setdefault('understanding_targets',{})
    if not targets.get('transfer'): targets['transfer']='Synthetic comparison payoff'
    data.setdefault('topic',{}).setdefault('current',{}).setdefault('question','Synthetic topic question')
    topic = data['topic']['current'].get('subject', 'Synthetic object')
    mechanisms = ['Synthetic feed synchronization', 'Synthetic load compensation']
    ident='TOPIC_SELECTION_SYNTHETIC'
    sources=data.setdefault('sources',[])
    if not any(s.get('id')==ident for s in sources):
        sources.append({'id':ident,'url':'https://example.org/synthetic-topic-fixture','title':'Synthetic fixture only',
             'publisher':'Synthetic, not an actual publisher','accessed_on':'2026-01-01','note':'Fabricated software source only',
             'scope_note':'Fabricated traceability row, not real scientific support','supported_claim_ids':[]})
    brief['topic_selection']={'audience_category':'ordinary_adults','conflict_or_question':'Synthetic explainable difference',
        'adult_relevance':'Synthetic relevance, not real interest','knowledge_increment':'Synthetic mechanism beyond premise',
        'source_ids':[ident],'causal_visualization':'Synthetic objects visibly change under a controlled condition',
        'feasibility':{'materials_and_rights_plan':'Synthetic original drawing plan','method':'Synthetic layered 2D',
                       'constraints':'Synthetic scope limits; no real production','blocking_gaps':[]},
        'alternatives':[{'question':'A different synthetic question','not_selected_reason':'Synthetic comparison of audience entry and visible payoff, not actual interest evidence'}],
        'editorial_screen':synthetic_editorial_screen(data['topic']['current']['question']),
        'topic':topic, 'mechanisms':mechanisms,
        'duplicate_check':synthetic_series_check(topic, data['topic']['current']['question'], mechanisms),
        'interest_basis':'editorial_hypothesis','audience_evidence':[],'disqualifiers':[],
        'review':{'status':'selected','reviewer':'synthetic editor, not a real review','reason':'Synthetic test of selection structure only'}}
    refresh_topic_selection_fixture(data)


def refresh_topic_selection_fixture(data):
    card=data.get('brief',{}).get('topic_selection')
    if isinstance(card,dict):card['review']['context_sha256']=selection_context_sha256(data)
