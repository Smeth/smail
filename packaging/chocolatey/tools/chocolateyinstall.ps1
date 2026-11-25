$ErrorActionPreference = 'Stop'

# Installateur officiel publié sur GitHub ; son empreinte SHA-256 est vérifiée avant l'installation.
$packageArgs = @{
  packageName    = $env:ChocolateyPackageName
  fileType       = 'exe'
  url64bit       = 'https://github.com/Smeth/smail/releases/download/v1.5.0/Smail-1.5.0-installation.exe'
  checksum64     = '222071E5447F20AA4A2767CD0B3D1B084A0F1D56CF43E64C318930CDFB35AC20'
  checksumType64 = 'sha256'
  silentArgs     = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CLOSEAPPLICATIONS'
  validExitCodes = @(0)
}
Install-ChocolateyPackage @packageArgs
