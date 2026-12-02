"""Jev (Typesafe AI `systemone`) client used by `lint` and `score`."""
import json
import ssl
import time
import urllib.error
import urllib.request


def ssl_context():
    """Default TLS context; set SSL_CERT_FILE to trust a proxy's CA bundle."""
    return ssl.create_default_context()


def ask(endpoint, model, key, state, questions, context, attempts=4):
    """Send one state and its noul questions; returns the parsed response.

    Retries 429, 5xx and network errors with backoff.
    Raises RuntimeError with the last error when every attempt failed or the error is not retryable.
    """
    body = json.dumps({'model': model, 'state': state, 'questions': questions}).encode()
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    err = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(endpoint, data=body, headers=headers)
            with urllib.request.urlopen(request, context=context, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            err = f'HTTP {e.code}: {e.read()[:300].decode(errors="replace")}'
            if e.code < 500 and e.code != 429:
                break
        except Exception as e:  # network errors are retried
            err = repr(e)[:300]
        time.sleep(2 ** attempt)
    raise RuntimeError(err)
