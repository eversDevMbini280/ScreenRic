# Signe un fichier au nom de MUPUNU InformatiX (certificat auto-signé), puis relit la signature.
param([Parameter(Mandatory)][string]$File)
$ErrorActionPreference = "Stop"
$pfx = Join-Path $env:RUNNER_TEMP "signature.p12"
[IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:SIGNING_P12))
$password = ConvertTo-SecureString $env:SIGNING_PASSWORD -AsPlainText -Force
$cert = Import-PfxCertificate -FilePath $pfx -Password $password -CertStoreLocation Cert:\CurrentUser\My
Remove-Item $pfx
$expected = [Security.Cryptography.X509Certificates.X509Certificate2]::new((Join-Path $PSScriptRoot "certificate.pem")).Thumbprint
foreach ($try in 1..4) {
  # L'heure certifiée garde la signature lisible après la fin du certificat.
  try { Set-AuthenticodeSignature $File $cert -HashAlgorithm SHA256 -TimestampServer http://timestamp.digicert.com | Out-Null } catch { Write-Host $_ }
  $s = Get-AuthenticodeSignature $File
  if ($s.TimeStamperCertificate) { break }
  Start-Sleep 5
}
Write-Host "$File : $($s.SignerCertificate.Subject), $($s.Status), heure : $($s.TimeStamperCertificate.Subject)"
if ($s.SignerCertificate.Thumbprint -ne $expected -or -not $s.TimeStamperCertificate -or $s.Status -in "NotSigned", "HashMismatch") { exit 1 }
