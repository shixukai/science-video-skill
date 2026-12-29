"""Synthetic segmented voice chain shared by render and packaging regressions."""
import json
from pathlib import Path
from types import SimpleNamespace


def _base_probe(args, **kwargs):
    exe = Path(str(args[0])).stem
    if exe == 'ffprobe':
        path = Path(args[-1])
        size = (1920, 1080)
        if path.suffix == '.png':
            from PIL import Image
            with Image.open(path) as im:
                size = im.size
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                'format': {'duration': '1', 'format_name': 'png_pipe'},
                'streams': [{'codec_type': 'video', 'width': size[0], 'height': size[1], 'codec_name': 'png', 'nb_read_frames': '1'}],
            }), stderr='')
        return SimpleNamespace(returncode=0, stdout=json.dumps({
            'format': {'duration': '1'},
            'streams': [{'codec_type': 'video', 'width': size[0], 'height': size[1], 'sample_aspect_ratio': '1:1', 'r_frame_rate': '25/1'}, {'codec_type': 'audio'}],
        }), stderr='')
    if exe == 'ffmpeg' and '-f' in args and 'null' in args:
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    raise AssertionError('Forbidden subprocess: ' + str(args))


def probe(args, **kwargs):
    """Extend the synthetic media probe only for ordered PCM takes."""
    path = Path(args[-1])
    if 'ffprobe' in args[0] and path.suffix in ('.wav', '.bin') and path.name != 'synthetic.bin':
        return SimpleNamespace(returncode=0, stdout=json.dumps({
            'format': {'duration': 0.5 if path.suffix == '.wav' else 1.0},
            'streams': [{'codec_type': 'audio', 'codec_name': 'pcm_f32le', 'sample_rate': 8000, 'channels': 1}],
        }))
    return _base_probe(args, **kwargs)


def attach_segmented_voice(f, voice, record, *, mastered=False):
    """Create only synthetic records/bytes; f is the in-memory gate test fixture."""
    (f.root / 'nested' / 'voice').mkdir(parents=True, exist_ok=True)
    voice.pop('generation_record')
    segments = []
    script = (f.root / 'script.txt').read_bytes()
    for n, text in enumerate((script[:10], script[10:]), 1):
        name = f'segment-{n}'
        (f.root / (name + '.txt')).write_bytes(text)
        (f.root / (name + '.wav')).write_bytes(name.encode())
        inp, out = f.ref(name + '.txt'), f.ref(name + '.wav')
        gen = dict(record, input={**inp, 'text_transformation': 'none'}, output=out,
                   runtime_parameters={'location': 'test'}, effective_generation_params={'speed': 1})
        segments.append({'id': name, 'input': inp, 'output': out,
                         'generation_record': f.write(f'nested/voice/{name}.json', gen)})
    voice['voice_override'] = record['voice_override']
    voice['generation_manifest'] = f.write('nested/voice/manifest.json', {
        'schema_version': 1, 'mode': 'ordered_full_segments', 'segments': segments,
        'script': f.ref('script.txt'), 'reason': {'kind': 'interface_limit', 'note': 'Synthetic limit',
                                                 'evidence': f.ref('script.txt')}})
    assembly = 'audio.bin'
    if mastered:
        assembly = 'assembly.bin'
        (f.root / assembly).write_bytes(b'synthetic complete assembly')
    voice['postprocess_record'] = f.write('nested/voice/concat.json', {
        'schema_version': 1, 'status': 'processed', 'mode': 'concatenate_full_segments',
        'sources': [{'segment_id': s['id'], **s['output']} for s in segments], 'output': f.ref(assembly),
        'steps': [{'tool': 'ffmpeg', 'version': 'synthetic', 'parameters': {'action': 'concat'}}]})
    if mastered:
        voice['postprocess_record'] = f.write('nested/voice/master.json', {
            'schema_version': 1, 'status': 'processed', 'mode': 'whole_track_linear_gain',
            'upstream_record': voice['postprocess_record'], 'source': f.ref(assembly), 'output': f.ref('audio.bin'),
            'steps': [{'tool': 'ffmpeg', 'version': 'synthetic', 'parameters': {
                'processing_mode': 'whole_track_linear_gain', 'gain_db': 1, 'output_sample_rate_hz': 8000,
                'codec': 'pcm_f32le', 'channels': 'preserve', 'speed_factor': 1, 'pitch_shift_semitones': 0,
                'per_shot_normalization': False, 'dynamic_compression': False}}]})
    voice['delivery_plan'].update(
        mode='context_preserving_segments', generation_manifest=voice['generation_manifest'],
        verified_method='synthetic method', capability_evidence='synthetic evidence',
        context_handoff='synthetic fixture handoff',
        segments=[{'id': s['id'], 'context_before': 'shared premise', 'context_after': 'shared premise',
                   'handoff_evidence': 'synthetic test'} for s in segments])
    voice['source_listen_review'] = {
        'status': 'pass', 'scope': 'assembled_voice_track', **f.ref('audio.bin'),
        'method': 'continuous_playback', 'playback_speed': 1, 'heard': True,
        'reviewer': 'synthetic fixture', 'capability': 'no actual listening', 'environment': 'synthetic fixture',
        'reviewed_at': '2026-01-01T00:00:00Z', 'boundaries': [{
            'left_segment_id': 'segment-1', 'right_segment_id': 'segment-2', 'at_seconds': 0.5,
            'range': [0.4, 0.6], 'note': 'fixture only', 'evidence': f.ref('script.txt')}]}
