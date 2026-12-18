"""Publish only byte-verified Lite downloads; exclude the main app and mappings."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import urlopen
from release_metadata import APP_ID, NAME, release_version


def artifact_specs(version):
    label = '_'.join(version.split('.')[:2])
    return [
        ('macos', 'arm64', 'zip', f'Rally_Connect_Lite_V{label}_macOS_Apple_Silicon.zip'),
        ('windows', 'x64', 'zip', f'Rally_Connect_Lite_V{label}_Windows_x64.zip'),
        ('linux', 'x64', 'deb', f'Rally_Connect_Lite_V{label}_Linux_Mint_amd64.deb'),
        ('linux', 'x64', 'tar.gz', f'Rally_Connect_Lite_V{label}_Linux_Mint_x64.tar.gz'),
    ]


def digest_stream(handle):
    digest = hashlib.sha256()
    while chunk := handle.read(1024 * 1024):
        digest.update(chunk)
    return digest.hexdigest()


def generate(downloads_root, base_url, platforms=None):
    if urlparse(base_url).scheme != 'https':
        raise ValueError('Public downloads require HTTPS')
    version = release_version()
    records = []
    if platforms:
        previous = json.loads((downloads_root / 'sweet-suite-release.json').read_text())
        if previous.get('schemaVersion') != 1 or previous.get('appId') != APP_ID:
            raise ValueError('Cannot merge a manifest for another schema or app')
        for record in previous['downloads']:
            if record['os'] in platforms:
                continue
            if urlparse(record['url']).scheme != 'https':
                raise ValueError('Retained downloads require HTTPS')
            with urlopen(record['url'], timeout=180) as response:
                if urlparse(response.url).scheme != 'https' or digest_stream(response) != record['sha256']:
                    raise ValueError(f"Retained published bytes differ: {record['url']}")
            records.append(record)
    for os_name, arch, fmt, name in artifact_specs(version):
        if platforms and os_name not in platforms:
            continue
        path = downloads_root / 'downloads' / name
        with path.open('rb') as handle:
            checksum = digest_stream(handle)
        url = base_url.rstrip('/') + '/downloads/' + quote(name)
        with urlopen(url, timeout=180) as response:
            if urlparse(response.url).scheme != 'https':
                raise ValueError('Redirect must remain HTTPS')
            if digest_stream(response) != checksum:
                raise ValueError(f'Published bytes differ: {url}')
        records.append(dict(version=version, os=os_name, arch=arch, format=fmt, url=url, sha256=checksum))
        print(f'Verified published bytes: {name} {checksum}')
    return dict(schemaVersion=1, appId=APP_ID, name=NAME, downloads=records)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--downloads-root', type=Path, required=True)
    parser.add_argument('--base-url', default='https://michaelbrandonfalk.github.io/rally-connect-input-csv-maker-lite-downloads/')
    parser.add_argument('--os', choices=['macos', 'windows', 'linux'], action='append',
                        help='Publish selected platforms; reverify and retain other existing records.')
    args = parser.parse_args()
    manifest = generate(args.downloads_root, args.base_url, args.os)
    target = args.downloads_root / 'sweet-suite-release.json'
    target.write_text(json.dumps(manifest, indent=2) + '\n')
    print(target)
