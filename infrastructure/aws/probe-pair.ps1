param([int]$Samples=100,[Parameter(Mandatory)][ValidatePattern("^[a-z0-9.-]+$")][string]$Alb)
if (!(Test-Path ./cbconfig) -or (Get-Location).Path.Split([IO.Path]::DirectorySeparatorChar)[-1] -ne "private") {
    throw "Run in infrastructure/aws/private"
}
if ((Test-Path scaling-public.csv) -or (Test-Path scaling-alb.csv)) {
    throw "Archive the prior probe files before running"
}
$hostsToCheck=@('https://cloudbox.rachiba.top',"http://$Alb")
$internal = Start-ThreadJob -ArgumentList $Samples,$hostsToCheck[1],$PWD.Path -ScriptBlock {
    param($n,$base,$dir)
    Set-Location $dir
    $remote='for i in $(seq 1 '+$n+'); do for path in readyz login; do echo -n "$(date -u +%FT%TZ),alb,$path,"; curl -so /dev/null -m 5 -w "%{http_code},%{time_total}\n" '+$base+'/$path; done; sleep 4; done'
    ssh -F cbconfig cb-origin $remote | ForEach-Object { $_ | Add-Content scaling-alb.csv }
}
try {
    foreach($i in 1..$Samples){
        foreach($route in 'readyz','login'){
            $utc=[datetime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
            curl.exe -so NUL -m 5 -w "$utc,https,$route,%{http_code},%{time_total},%{time_namelookup},%{time_connect},%{time_appconnect},%{time_starttransfer}\n" "$($hostsToCheck[0])/$route" | Add-Content scaling-public.csv
        }
        Start-Sleep -Seconds 3
    }
} finally {
    Receive-Job $internal -Wait -AutoRemoveJob
}
