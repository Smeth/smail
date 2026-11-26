$ErrorActionPreference = 'Stop'

# Désinstallation par le désinstallateur Inno Setup (vos messages restent sur le serveur). Nom affiché :
# « Sirro Mail » depuis le renommage, « Smail » pour les versions précédentes.
[array]$keys = @(Get-UninstallRegistryKey -SoftwareName 'Sirro Mail*') + @(Get-UninstallRegistryKey -SoftwareName 'Smail*')
foreach ($key in $keys) {
  if ($key.UninstallString) {
    Uninstall-ChocolateyPackage -PackageName $env:ChocolateyPackageName -FileType 'exe' `
      -SilentArgs '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -File ($key.UninstallString -replace '"', '')
  }
}
