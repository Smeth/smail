$ErrorActionPreference = 'Stop'

# Désinstallation par le désinstallateur Inno Setup de Smail (vos messages restent sur le serveur).
[array]$keys = Get-UninstallRegistryKey -SoftwareName 'Smail*'
foreach ($key in $keys) {
  if ($key.UninstallString) {
    Uninstall-ChocolateyPackage -PackageName $env:ChocolateyPackageName -FileType 'exe' `
      -SilentArgs '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -File ($key.UninstallString -replace '"', '')
  }
}
