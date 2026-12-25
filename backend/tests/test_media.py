import base64
from friday import media
from friday.config import settings


def enable(monkeypatch):
    monkeypatch.setattr(settings, 'owner_email', 'alice@example.com')
    monkeypatch.setattr(settings, 'media_enabled', True)
    monkeypatch.setattr(settings, 'media_image_key', 'test-image-key')
    monkeypatch.setattr(settings, 'media_video_key', 'test-video-key')


def test_disabled_and_owner_only(client, monkeypatch):
    assert client.get('/api/media/status').status_code == 403
    monkeypatch.setattr(settings, 'owner_email', 'alice@example.com')
    status = client.get('/api/media/status').json()
    assert status['enabled'] is False and not status['image']['configured']
    denied = client.post('/api/media/generate', json={'kind': 'image', 'prompt': 'test', 'confirmed': True})
    assert denied.status_code == 503
    assert client.get('/api/me').json()['jobs_today'] == 0


def test_image_explicit_confirmation_and_provider_payload(client, monkeypatch):
    enable(monkeypatch)
    encoded = base64.b64encode(b'\x89PNG\r\n\x1a\nfixture').decode()
    calls = []
    def stub(url, headers, payload):
        calls.append((url, headers, payload))
        return {'data': [{'b64_json': encoded}]}
    monkeypatch.setattr(media, '_post_json', stub)
    request = {'kind': 'image', 'prompt': 'A landscape', 'aspect': 'landscape'}
    assert client.post('/api/media/generate', json=request).status_code == 422
    assert client.post('/api/media/generate', json={**request, 'confirmed': True, 'url': 'https://example.test'}).status_code == 422
    assert not calls
    r = client.post('/api/media/generate', json={**request, 'confirmed': True})
    assert r.status_code == 200
    assert r.json() == {'kind':'image', 'mime_type':'image/png', 'model':media.IMAGE_MODEL, 'data':encoded}
    assert calls == [(media.IMAGE_ENDPOINT, {'Authorization':'Bearer test-image-key'},
                      {'model':media.IMAGE_MODEL,'prompt':'A landscape','size':'1536x1024','n':1,
                       'quality':'low','output_format':'png','moderation':'auto'})]
    assert 'test-image-key' not in client.get('/api/media/status').text
    assert client.get('/api/me').json()['jobs_today'] == 1


def test_video_supported_format_and_ordinary_moderation(client, monkeypatch):
    enable(monkeypatch)
    encoded = base64.b64encode(b'\x00\x00\x00\x18ftypisomfixture').decode()
    def stub(url, headers, payload):
        assert url == media.VIDEO_ENDPOINT
        assert headers == {'x-goog-api-key':'test-video-key'}
        assert payload['model'] == media.VIDEO_MODEL
        assert payload['response_format'] == {'type':'video','aspect_ratio':'9:16','duration':'3s','resolution':'720p'}
        assert payload['input'].endswith('no music or sound.')
        return {'status':'completed','steps':[{'type':'model_output','content':[{
            'type':'video','mime_type':'video/mp4','data':encoded}]}]}
    monkeypatch.setattr(media, '_post_json', stub)
    body = {'kind':'video','prompt':'Snowfall','confirmed':True}
    assert client.post('/api/media/generate', json={**body,'aspect':'square'}).status_code == 422
    r = client.post('/api/media/generate', json={**body,'aspect':'portrait'})
    assert r.status_code == 200 and r.json()['data'] == encoded
    assert client.get('/api/me').json()['jobs_today'] == 1


def test_provider_error_consumes_quota_and_does_not_retry(client, monkeypatch):
    enable(monkeypatch)
    monkeypatch.setattr(settings, 'daily_jobs', 1)
    calls = []
    def stub(*args):
        calls.append(args)
        return {'data':[{'b64_json':'not an image'}]}
    monkeypatch.setattr(media, '_post_json', stub)
    request = {'kind':'image','prompt':'Snowfall','confirmed':True}
    assert client.post('/api/media/generate', json=request).status_code == 502
    assert client.post('/api/media/generate', json=request).status_code == 429
    assert len(calls) == 1
