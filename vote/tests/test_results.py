import io
import urllib.error

import pytest

import app as vote_app


@pytest.fixture
def client():
    vote_app.app.config['TESTING'] = True
    with vote_app.app.test_client() as client:
        yield client


def stub_stats(monkeypatch, body=None, error=None):
    urls = []

    def urlopen(url, timeout):
        urls.append(url)
        if error:
            raise error
        return io.BytesIO(body)

    monkeypatch.setattr(vote_app.urllib.request, 'urlopen', urlopen)
    return urls


def test_results_returns_counts_from_result_service(client, monkeypatch):
    urls = stub_stats(monkeypatch, b'{"a": 3, "b": 1, "other": 9}')

    resp = client.get('/results')

    assert urls == ['http://result/stats']
    assert resp.status_code == 200
    assert resp.get_json() == {'a': 3, 'b': 1}
    assert resp.headers['Cache-Control'] == 'no-store'


@pytest.mark.parametrize('stub', [
    {'error': urllib.error.URLError('connection refused')},
    {'error': TimeoutError()},
    {'body': b'<html>not json</html>'},
    {'body': b'{"a": 3}'},
])
def test_results_returns_503_when_counts_are_unavailable(client, monkeypatch, stub):
    stub_stats(monkeypatch, **stub)

    resp = client.get('/results')

    assert resp.status_code == 503
    assert resp.get_json() == {'error': 'Could not load results'}


def test_results_board_sits_above_the_vote_form(client):
    html = client.get('/').get_data(as_text=True)

    assert 'Results Board' in html
    assert html.index('id="results-board"') < html.index('id="choice"')
