$Backend = "C:\Users\Trishalaa\Desktop\Speechtranslatorbackend"
$Frontend = "C:\Users\Trishalaa\Desktop\Speechtranslatorfrontend"

function Wait-ForServiceReady {
    param(
        [string]$Name,
        [string]$HealthUrl,
        [int]$TimeoutSeconds = 60
    )

    $Deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    $LastError = "No successful health response received."
    while ([DateTime]::UtcNow -lt $Deadline) {
        try {
            $Health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
            if ($Health.ready -eq $true) {
                Write-Host "$Name is ready." -ForegroundColor Green
                return $true
            }
            if ($Health.error) {
                $LastError = $Health.error
            }
        }
        catch {
            $LastError = $_.Exception.Message
        }
        Start-Sleep -Seconds 1
    }

    Write-Warning "$Name did not become ready within $TimeoutSeconds seconds. Last check: $LastError"
    return $false
}

function Start-ServiceWindow {
    param(
        [string]$Name,
        [int]$Port,
        [string]$Directory,
        [string]$Command,
        [string]$HealthUrl = ""
    )

    $Existing = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue

    if ($Existing) {
        if ($HealthUrl) {
            [void](Wait-ForServiceReady -Name $Name -HealthUrl $HealthUrl)
        }
        else {
            Write-Host "$Name is already running on port $Port. Skipping." -ForegroundColor Yellow
        }
        return
    }

    Start-Process powershell.exe `
        -WorkingDirectory $Directory `
        -ArgumentList "-NoExit", "-Command", $Command

    if ($HealthUrl) {
        [void](Wait-ForServiceReady -Name $Name -HealthUrl $HealthUrl)
    }
    else {
        Write-Host "Started $Name on port $Port." -ForegroundColor Green
        Start-Sleep -Seconds 2
    }
}

Start-ServiceWindow "Mithi" 5003 $Backend "& '$Backend\mithi_test_env\Scripts\python.exe' '$Backend\mithi_service.py'"

Start-ServiceWindow "MeloTTS" 5005 $Backend "& '$Backend\melo_env\Scripts\python.exe' '$Backend\melo_service.py'"

Start-ServiceWindow "Qwen3-TTS" 5001 $Backend "& '$Backend\qwen_tts_env\Scripts\python.exe' '$Backend\qwen_service.py'"

Start-ServiceWindow "Kokoro" 5002 $Backend "& '$Backend\kokoro_env\Scripts\python.exe' '$Backend\kokoro_service.py'"

Start-ServiceWindow "OmniVoice" 5004 $Backend "& '$Backend\omnivoice_test_env\Scripts\python.exe' '$Backend\omnivoice_service.py'"

Write-Host "Australian male TTS uses the local Piper Banjo voice; Orpheus is not started by default." -ForegroundColor Cyan

Start-ServiceWindow "Flask Backend" 5000 $Backend "& '$Backend\venv_gpu_test\Scripts\python.exe' '$Backend\run_linguavoice_gpu.py'"

Start-ServiceWindow "React Frontend" 5173 $Frontend "npm run dev"

Write-Host "`nTrioTalk startup commands completed." -ForegroundColor Cyan
