"""Generate a private development CA and server certificate without changing system trust."""
import argparse
import ipaddress
import os
from pathlib import Path
import re
import subprocess
import tempfile


def generate(destination, hosts):
    names = []
    for host in dict.fromkeys(['localhost', '127.0.0.1', *hosts]):
        try:
            name = 'IP:' + str(ipaddress.ip_address(host))
        except ValueError:
            if len(host) > 253 or not all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',
                                                     part) for part in host.split('.')):
                raise ValueError('Hosts must be literal IP addresses or DNS names, without ports or URLs')
            name = 'DNS:' + host
        names.append(name)
    destination = Path(destination).resolve()
    if destination.exists():
        raise ValueError('Destination exists; refusing to overwrite certificates or keys')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.tls-', dir=destination.parent) as temporary:
        folder = Path(temporary)
        (folder / 'server.ext').write_text('basicConstraints=critical,CA:FALSE\n'
            'keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n'
            'subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n'
            'subjectAltName=' + ','.join(names) + '\n')
        commands = [
            ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes',
             '-keyout', 'ca.key', '-out', 'ca.crt', '-days', '365', '-sha256',
             '-subj', '/CN=Attendance local development CA', '-addext', 'basicConstraints=critical,CA:TRUE',
             '-addext', 'keyUsage=critical,keyCertSign,cRLSign'],
            ['req', '-new', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes',
             '-keyout', 'server.key', '-out', 'server.csr', '-subj', '/CN=Attendance development server'],
            ['x509', '-req', '-in', 'server.csr', '-CA', 'ca.crt', '-CAkey', 'ca.key', '-CAcreateserial',
             '-out', 'server.crt', '-days', '90', '-sha256', '-extfile', 'server.ext'],
        ]
        for command in commands:
            subprocess.run(['openssl', *command], cwd=folder, check=True, capture_output=True)
        for name in ('server.csr', 'server.ext', 'ca.srl'):
            (folder / name).unlink()
        for path in folder.iterdir():
            path.chmod(0o600 if path.suffix == '.key' else 0o644)
        # Rename only after all commands succeed; failed generation leaves no partial destination.
        folder.rename(destination)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', action='append', required=True, help='Stable server LAN IP or DNS name; repeat for additional names')
    parser.add_argument('--output', default='var/tls')
    args = parser.parse_args()
    previous = os.umask(0o077)
    try:
        destination = generate(args.output, args.host)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    finally:
        os.umask(previous)
    print(f'Created {destination}/server.crt and server.key; CA certificate: {destination}/ca.crt')
    print('No system/browser trust store was changed. Keep ca.key private; see docs/HTTPS.md.')


if __name__ == '__main__':
    main()
