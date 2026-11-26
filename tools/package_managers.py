"""Manifestes winget et paquet Chocolatey d’une version publiée de Sirro Mail.

  python tools/package_managers.py 1.5.0
      -> packaging/winget/manifests/s/Smeth-Dev/SirroMail/1.5.0/*.yaml   (à proposer à microsoft/winget-pkgs)
      -> packaging/chocolatey/sirro-mail.nuspec + tools/*.ps1              (puis : choco pack, choco push)

L’installateur n’est jamais copié : winget et Chocolatey le téléchargent depuis la release GitHub et vérifient
son empreinte SHA-256 (calculée ici à partir du fichier publié, ou passée avec --sha256)."""
import hashlib
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'Smeth/smail'
PRODUCT_CODE = '{BEC3FF36-BEB3-4906-94C3-4C842D3CAA1B}_is1'  # AppId Inno Setup + « _is1 » : ne jamais changer.
SUMMARY_EN = 'Simple, fast and privacy-friendly email client for Windows'
SUMMARY_FR = 'Client mail Windows simple, rapide et respectueux de votre vie privée'
DESCRIPTION_EN = (
    'Sirro Mail is a desktop email client for Windows that works with any IMAP/SMTP service (Gmail, Outlook.com, Yahoo, '
    'iCloud, your hosting provider). Your mail and settings stay on your PC: no Sirro Mail account, no intermediate '
    'server, no ads, no data collection. Spell checker, formatting, background sending with undo and scheduled '
    'send, conversation view, advanced search, sorting rules, junk filter, offline mode, encrypted backup, light, '
    'dark or same-as-Windows theme. English and French interface.')
DESCRIPTION_FR = (
    'Sirro Mail est un client mail de bureau pour Windows qui fonctionne avec toutes les messageries IMAP/SMTP (Gmail, '
    'Outlook.com, Yahoo, iCloud, votre hébergeur). Vos mails et vos réglages restent sur votre PC : pas de compte '
    'Sirro Mail, pas de serveur intermédiaire, pas de publicité, aucune collecte de données. Correcteur d’orthographe, '
    'mise en forme, envoi en arrière-plan avec annulation et envoi programmé, vue par conversation, recherche '
    'avancée, règles de tri, filtre anti-spam, mode hors ligne, sauvegarde chiffrée, thème clair, sombre ou comme '
    'Windows. Interface en français et en anglais.')
TAGS = ['email', 'mail', 'imap', 'smtp', 'email-client', 'gmail', 'outlook', 'privacy', 'open-source']


def installer_url(version: str) -> str:
    return f'https://github.com/{REPOSITORY}/releases/download/v{version}/Smail-{version}-installation.exe'


def sha256_of(url: str) -> str:
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=120) as response:  # Release GitHub publique (redirection suivie).
        for chunk in iter(lambda: response.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest().upper()


def winget(version: str, sha: str) -> Path:
    folder = ROOT / 'packaging' / 'winget' / 'manifests' / 's' / 'Smeth-Dev' / 'SirroMail' / version
    folder.mkdir(parents=True, exist_ok=True)
    header = '# yaml-language-server: $schema=https://aka.ms/winget-manifest.{kind}.1.6.0.schema.json\n\n'
    common = f'PackageIdentifier: Smeth-Dev.SirroMail\nPackageVersion: {version}\n'
    (folder / 'Smeth-Dev.SirroMail.yaml').write_text(
        header.format(kind='version') + common + 'DefaultLocale: en-US\nManifestType: version\nManifestVersion: 1.6.0\n',
        encoding='utf-8')
    (folder / 'Smeth-Dev.SirroMail.installer.yaml').write_text(
        header.format(kind='installer') + common +
        'MinimumOSVersion: 10.0.17763.0\n'
        'InstallerType: inno\n'
        'Scope: user\n'  # PrivilegesRequired=lowest : installation dans le profil, sans droits administrateur.
        'InstallModes:\n- interactive\n- silent\n- silentWithProgress\n'
        'UpgradeBehavior: install\n'
        'Protocols:\n- mailto\n'
        f'ProductCode: \'{PRODUCT_CODE}\'\n'
        'Installers:\n'
        '- Architecture: x64\n'
        f'  InstallerUrl: {installer_url(version)}\n'
        f'  InstallerSha256: {sha}\n'
        'ManifestType: installer\nManifestVersion: 1.6.0\n', encoding='utf-8')
    tags = ''.join(f'- {tag}\n' for tag in TAGS)
    for locale, kind, summary, description, notes in (
            ('en-US', 'defaultLocale', SUMMARY_EN, DESCRIPTION_EN, 'Release notes'),
            ('fr-FR', 'locale', SUMMARY_FR, DESCRIPTION_FR, 'Notes de version')):
        (folder / f'Smeth-Dev.SirroMail.locale.{locale}.yaml').write_text(
            header.format(kind=kind) + common +
            f'PackageLocale: {locale}\n'
            'Publisher: Smeth-Dev\n'
            f'PublisherUrl: https://github.com/{REPOSITORY.split("/")[0]}\n'
            f'PublisherSupportUrl: https://github.com/{REPOSITORY}/issues\n'
            f'PrivacyUrl: https://github.com/{REPOSITORY}/blob/main/PRIVACY.md\n'
            'Author: Smeth-Dev\n'
            'PackageName: Sirro Mail\n'
            f'PackageUrl: https://github.com/{REPOSITORY}\n'
            'License: MIT\n'
            f'LicenseUrl: https://github.com/{REPOSITORY}/blob/main/LICENSE\n'
            'Copyright: © 2026 Smeth-Dev\n'
            f'ShortDescription: {summary}\n'
            f'Description: |-\n  {description}\n'  # Bloc YAML : « : » et apostrophes sans échappement.
            + ('Moniker: sirro\n' if locale == 'en-US' else '')  # Seulement dans la langue par défaut.
            + f'Tags:\n{tags}'
            f'ReleaseNotesUrl: https://github.com/{REPOSITORY}/releases/tag/v{version}\n'
            f'ManifestType: {kind}\nManifestVersion: 1.6.0\n', encoding='utf-8')
    return folder


def chocolatey(version: str, sha: str) -> Path:
    folder = ROOT / 'packaging' / 'chocolatey'
    (folder / 'tools').mkdir(parents=True, exist_ok=True)
    from xml.sax.saxutils import escape
    (folder / 'sirro-mail.nuspec').write_text(f'''<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>sirro-mail</id>
    <version>{version}</version>
    <title>Sirro Mail</title>
    <authors>Smeth-Dev</authors>
    <owners>smeth-dev</owners>
    <projectUrl>https://github.com/{REPOSITORY}</projectUrl>
    <iconUrl>https://raw.githubusercontent.com/{REPOSITORY}/main/mailclient/ui/assets/smail.png</iconUrl>
    <copyright>© 2026 Smeth-Dev</copyright>
    <licenseUrl>https://github.com/{REPOSITORY}/blob/main/LICENSE</licenseUrl>
    <requireLicenseAcceptance>false</requireLicenseAcceptance>
    <projectSourceUrl>https://github.com/{REPOSITORY}</projectSourceUrl>
    <packageSourceUrl>https://github.com/{REPOSITORY}/tree/main/packaging/chocolatey</packageSourceUrl>
    <docsUrl>https://github.com/{REPOSITORY}#readme</docsUrl>
    <bugTrackerUrl>https://github.com/{REPOSITORY}/issues</bugTrackerUrl>
    <tags>{' '.join(TAGS)}</tags>
    <summary>{escape(SUMMARY_EN)}</summary>
    <description>{escape(DESCRIPTION_EN)}

Sirro Mail updates itself from GitHub releases (each new version is offered and installed after the user's approval).
Privacy policy: https://github.com/{REPOSITORY}/blob/main/PRIVACY.md</description>
    <releaseNotes>https://github.com/{REPOSITORY}/releases/tag/v{version}</releaseNotes>
  </metadata>
  <files>
    <file src="tools\\**" target="tools" />
  </files>
</package>
''', encoding='utf-8')
    (folder / 'tools' / 'chocolateyinstall.ps1').write_text(f'''$ErrorActionPreference = 'Stop'

# Installateur officiel publié sur GitHub ; son empreinte SHA-256 est vérifiée avant l'installation.
$packageArgs = @{{
  packageName    = $env:ChocolateyPackageName
  fileType       = 'exe'
  url64bit       = '{installer_url(version)}'
  checksum64     = '{sha}'
  checksumType64 = 'sha256'
  silentArgs     = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CLOSEAPPLICATIONS'
  validExitCodes = @(0)
}}
Install-ChocolateyPackage @packageArgs
''', encoding='utf-8')
    (folder / 'tools' / 'chocolateyuninstall.ps1').write_text(r'''$ErrorActionPreference = 'Stop'

# Désinstallation par le désinstallateur Inno Setup de Sirro Mail (vos messages restent sur le serveur).
# Seule la clé de son identifiant d'installation est lue, et le programme lancé doit être son désinstallateur :
# un autre logiciel au nom proche ne peut pas être exécuté avec les droits administrateur.
$id = '{BEC3FF36-BEB3-4906-94C3-4C842D3CAA1B}_is1'
$roots = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
         'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
         'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
foreach ($root in $roots) {
  $key = Get-ItemProperty -LiteralPath (Join-Path $root $id) -ErrorAction SilentlyContinue
  if (-not $key -or -not $key.UninstallString) { continue }
  $file = $key.UninstallString -replace '"', ''
  if ($file -notmatch '\\Smail\\unins\d{3}\.exe$' -or -not (Test-Path -LiteralPath $file)) { continue }
  Uninstall-ChocolateyPackage -PackageName $env:ChocolateyPackageName -FileType 'exe' `
    -SilentArgs '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -File $file
}
''', encoding='utf-8')
    return folder


def main(arguments):
    if not arguments:
        raise SystemExit(__doc__)
    version = arguments[0]
    sha = arguments[arguments.index('--sha256') + 1].upper() if '--sha256' in arguments else sha256_of(installer_url(version))
    print('SHA-256 :', sha)
    print('winget     :', winget(version, sha))
    print('Chocolatey :', chocolatey(version, sha))


if __name__ == '__main__':
    main(sys.argv[1:])
