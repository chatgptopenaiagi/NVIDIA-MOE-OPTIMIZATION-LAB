[CmdletBinding()]param([string]$Config,[switch]$HardwareOnly)
. "$PSScriptRoot/Lab.ps1"
[IO.Directory]::CreateDirectory($DataDir)|Out-Null
$os=Get-CimInstance Win32_OperatingSystem
$cpu=@(Get-CimInstance Win32_Processor | Select Name,Architecture,NumberOfCores,NumberOfLogicalProcessors,L2CacheSize,L3CacheSize)
$isa=@{}
foreach($name in 'Avx','Avx2','Fma','Bmi2','Avx512F'){$t="System.Runtime.Intrinsics.X86.$name" -as [type];if($t){$isa[$name]=$t::IsSupported}}
$command=Get-Command nvidia-smi -EA SilentlyContinue | Select-Object -First 1
$gpus=@()
if($command){
    $fields='name,compute_cap,driver_version,memory.total,memory.free,pcie.link.gen.max,pcie.link.width.max,pcie.link.gen.current,pcie.link.width.current,temperature.gpu,power.draw'
    $gpuRows=@(& $command.Source "--query-gpu=$fields" --format=csv,noheader,nounits)
    if(!$LASTEXITCODE){$gpus=@($gpuRows | ConvertFrom-Csv -Header ($fields.Split(',')))}
}
$roots=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select DeviceID,Size,FreeSpace)
$graphics=@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory -EA SilentlyContinue | Select DedicatedUsage,SharedUsage)
$dxFile=Join-Path $DataDir 'display-capacity.json'
if(!(Test-Path $dxFile)){
    $xml=Join-Path $DataDir ("dxdiag-"+[guid]::NewGuid().ToString('N')+".xml")
    $p=Start-Process dxdiag -ArgumentList @('/whql:off','/x',('"'+$xml+'"')) -WindowStyle Hidden -PassThru
    if($p.WaitForExit(60000) -and (Test-Path $xml)){
        $d=@(([xml](Get-Content -LiteralPath $xml -Raw)).DxDiag.DisplayDevices.DisplayDevice | Select CardName,DedicatedMemory,SharedMemory)
        ConvertTo-Json -InputObject $d | Set-Content $dxFile
        Remove-Item -LiteralPath $xml
    }
}
$hw=[ordered]@{backend='windows-cuda';os=$os.Caption;build=$os.BuildNumber;cpu=$cpu;isa=$isa;memory=@(Get-CimInstance Win32_PhysicalMemory|Select Capacity,ConfiguredClockSpeed,Speed,BankLabel);availableKiB=$os.FreePhysicalMemory;gpu=$gpus;displayUsage=$graphics;displayCapacity=if(Test-Path $dxFile){Get-Content $dxFile -Raw|ConvertFrom-Json};storage=$roots;cudaPaths=@(Get-ChildItem Env: | Where-Object Name -match '^CUDA_PATH(_V[0-9_]+)?$'|Select -Expand Value);toolPaths=@(Get-Command llama-server,nvcc,cmake,ninja -EA SilentlyContinue|Select Name,Source);pagefile=@(Get-CimInstance Win32_PageFileUsage | Select AllocatedBaseSize,CurrentUsage)}
$hw|ConvertTo-Json -Depth 7|Set-Content (Join-Path $DataDir 'hardware.json')
if($HardwareOnly){return}
$argsList=@('discover')
if($Config){$argsList+=@('--config',$Config)}
Invoke-Engine $argsList
