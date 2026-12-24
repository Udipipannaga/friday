"""Optional, owner-invoked media generation with official provider endpoints."""
import base64
import binascii
import json
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

IMAGE_MODEL = 'gpt-image-2.6-flare'
VIDEO_MODEL = 'gemini-omni-1.2-flash'
IMAGE_ENDPOINT = 'https://api.openai.com/v1/images/generations'
VIDEO_ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/interactions'
# Keep response allocation bounded even when a provider sends malformed output.
MAX_RESPONSE = 24 * 1024 * 1024


class MediaError(Exception):
    pass


class MediaInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    kind: Literal['image', 'video']
    prompt: str = Field(min_length=1, max_length=4000)
    aspect: Literal['square', 'landscape', 'portrait'] = 'landscape'
    confirmed: Literal[True]


def configuration(settings):
    return {
        'enabled': bool(settings.media_enabled),
        'image': {'configured': bool(settings.media_enabled and settings.media_image_key), 'provider': 'OpenAI', 'model': IMAGE_MODEL},
        'video': {'configured': bool(settings.media_enabled and settings.media_video_key), 'provider': 'Google Gemini', 'model': VIDEO_MODEL},
    }


def _post_json(url, headers, payload):
    try:
        with httpx.Client(timeout=httpx.Timeout(240, connect=10), follow_redirects=False, trust_env=False) as client:
            with client.stream('POST', url, headers=headers, json=payload) as response:
                if response.status_code != 200:
                    if response.status_code in (401, 403):
                        raise MediaError('Provider rejected access or the request. Check model access and provider policy.')
                    if response.status_code in (402, 429):
                        raise MediaError('Provider credits, billing or rate limit blocked the request.')
                    if response.status_code in (400, 422):
                        raise MediaError('Provider rejected the request. Review its requirements and safety policy.')
                    raise MediaError('Provider did not complete the request. Check provider usage before retrying.')
                data = bytearray()
                for chunk in response.iter_bytes():
                    if len(data) + len(chunk) > MAX_RESPONSE:
                        raise MediaError('Provider output exceeded the studio size limit.')
                    data.extend(chunk)
                return json.loads(data)
    except (httpx.HTTPError, ValueError, UnicodeError) as exc:
        raise MediaError('Media result could not be verified. Check provider usage before retrying.') from exc


def _validated_media(encoded, kind):
    if not isinstance(encoded, str) or len(encoded) > MAX_RESPONSE:
        raise MediaError('No supported media returned by the provider.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise MediaError('Provider returned malformed media.') from exc
    if kind == 'image' and not raw.startswith(b'\x89PNG\r\n\x1a\n'):
        raise MediaError('Provider output was not a PNG image.')
    if kind == 'video' and (len(raw) < 12 or raw[4:8] != b'ftyp'):
        raise MediaError('Provider output was not an MP4 video.')
    return encoded


def generate(settings, request):
    if not configuration(settings)[request.kind]['configured']:
        raise MediaError('Enable the studio and configure the selected provider on the server.')
    if request.kind == 'image':
        size = {'square': '1024x1024', 'landscape': '1536x1024', 'portrait': '1024x1536'}[request.aspect]
        result = _post_json(IMAGE_ENDPOINT, {'Authorization': 'Bearer ' + settings.media_image_key}, {
            'model': IMAGE_MODEL, 'prompt': request.prompt, 'size': size, 'n': 1,
            'quality': 'low', 'output_format': 'png', 'moderation': 'auto',
        })
        try:
            encoded = result['data'][0]['b64_json']
        except (KeyError, TypeError, IndexError):
            raise MediaError('No image returned by the provider.') from None
        return {'kind': 'image', 'mime_type': 'image/png', 'model': IMAGE_MODEL,
                'data': _validated_media(encoded, 'image')}
    if request.aspect == 'square':
        raise MediaError('Choose landscape or portrait for video.')
    aspect_ratio = {'landscape': '16:9', 'portrait': '9:16'}[request.aspect]
    result = _post_json(VIDEO_ENDPOINT, {'x-goog-api-key': settings.media_video_key}, {
        'model': VIDEO_MODEL,
        'input': request.prompt + '\nMake a silent visual clip only, with no music or sound.',
        'response_format': {'type': 'video', 'aspect_ratio': aspect_ratio, 'duration': '3s', 'resolution': '720p'},
    })
    if not isinstance(result, dict) or result.get('status') != 'completed':
        raise MediaError('Provider did not return a completed video. Check provider usage before retrying.')
    encoded = None
    # The documented REST format contains model_output content items; never
    # follow returned URLs or accept uploaded/remote reference assets.
    steps = result.get('steps')
    if not isinstance(steps, list):
        raise MediaError('Provider returned malformed video metadata.')
    for step in steps:
        if not isinstance(step, dict) or step.get('type') != 'model_output':
            continue
        content = step.get('content')
        if not isinstance(content, list):
            continue
        for item in content:
            if isinstance(item, dict) and item.get('type') == 'video' and item.get('mime_type') == 'video/mp4':
                encoded = item.get('data')
                break
        if encoded is not None:
            break
    return {'kind': 'video', 'mime_type': 'video/mp4', 'model': VIDEO_MODEL,
            'data': _validated_media(encoded, 'video')}
