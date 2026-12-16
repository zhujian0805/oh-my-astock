"""Check all three production origins using the existing Container Apps secret."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

HOSTS = (
    'oh-my-astock-api.delightfulwater-f85ebaf5.eastasia.azurecontainerapps.io',
    'oh-my-astock-api-sea.bravehill-b2eb1135.southeastasia.azurecontainerapps.io',
    'oh-my-astock-api-jpe.thankfulcoast-de9a05ea.japaneast.azurecontainerapps.io',
)


def get(url, expected, key=None):
    """Use system TLS trust and pass authorization over stdin, never argv."""
    output = subprocess.check_output([
        'curl', '-q', '-sS', '--max-time', '90', '-H', '@-', '-w', '%{http_code}', url,
    ], input=f'X-Astock-Origin-Key: {key}\n' if key else '', text=True)
    if output[-3:] != str(expected):
        raise ValueError(f'{url}: HTTP {output[-3:]}, expected {expected}')
    return output[:-3]


def check(host, key):
    """Check readiness, access control and actual market data."""
    base = 'https://' + host
    quote = base + '/api/market/quote/sh600000'
    get(base + '/health', 204)
    get(quote, 403)
    data = json.loads(get(quote, 200, key))
    if data.get('code') != 0 or not data['data'].get('sh600000'):
        raise ValueError('Missing quote')
    print(host, 'health 204, anonymous 403, quote 200 (sh600000)')


if __name__ == '__main__':
    key = subprocess.check_output([
        'az', 'containerapp', 'secret', 'show', '-g', 'rg-oh-my-astock',
        '-n', 'oh-my-astock-api', '--secret-name', 'origin-key',
        '--query', 'value', '-o', 'tsv', '--only-show-errors',
    ], text=True).strip()
    if not key:
        raise SystemExit('Origin key unavailable')
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = [pool.submit(check, host, key) for host in HOSTS]
        for result in results:
            result.result()
