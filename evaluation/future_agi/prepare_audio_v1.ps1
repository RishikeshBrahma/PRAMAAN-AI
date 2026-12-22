# Local Windows speech synthesis only. No network or external voices.
$ErrorActionPreference = 'Stop'
$dataset = Get-Content -Raw -Encoding utf8 (Join-Path $PSScriptRoot 'dataset-v1.0.0.json') | ConvertFrom-Json
$cases = @($dataset | Where-Object { $_.category -eq 'multilingual_speech' })
$voices = @()
$synth = $null
try {
    Add-Type -AssemblyName System.Speech
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $voices = @($synth.GetInstalledVoices() | Where-Object Enabled | ForEach-Object { $_.VoiceInfo })
} catch {
    $voices = @()
}
$results = @()
try {
    foreach ($case in $cases) {
        $language = $case.input.language
        $culture = switch ($language) {
            'hi' { 'hi-IN' }
            'hi-en' { 'hi-IN' }
            'or' { 'or-IN' }
            'or-en' { 'or-IN' }
            'en' { 'en-IN' }
        }
        $voice = @($voices | Where-Object { $_.Culture.Name -eq $culture } | Select-Object -First 1)
        $status = 'blocked'
        $reason = 'No matching installed local voice'
        $asset = $null
        if ($voice.Count -gt 0 -and $null -ne $synth) {
            if ($null -eq $case.expected_output.value) {
                $reason = 'Ambiguous audio requires a separately reviewed signal construction'
            } else {
                $dir = Join-Path $PSScriptRoot 'audio-v1.0.0'
                New-Item -ItemType Directory -Force $dir | Out-Null
                $path = Join-Path $dir ($case.case_id + '.wav')
                if (Test-Path $path) { throw 'Existing audio asset; preserve it before regenerating.' }
                $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
                    16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
                    [System.Speech.AudioFormat.AudioChannel]::Mono)
                $synth.SelectVoice($voice[0].Name)
                $synth.SetOutputToWaveFile($path, $format)
                $synth.Speak([string]$case.input.synthetic_speech_script)
                $synth.SetOutputToNull()
                $status = 'generated_unreviewed'
                $reason = 'Review pronunciation and code mixing before inference'
                $asset = 'audio-v1.0.0/' + $case.case_id + '.wav'
            }
        }
        $results += @{ case_id = $case.case_id; culture = $culture; status = $status; reason = $reason; asset = $asset }
    }
} finally {
    if ($null -ne $synth) { $synth.Dispose() }
}
$manifest = Join-Path $PSScriptRoot 'audio-preflight-v1.0.0-phase6.8.4.json'
if (Test-Path $manifest) { throw 'Existing preflight manifest; preserve it before rerunning.' }
@{ dataset_version = '1.0.0'; installed_voice_count = $voices.Count; cases = $results } |
    ConvertTo-Json -Depth 6 | Set-Content -Encoding utf8 $manifest
Write-Output ("Speech cases: " + $results.Count + "; generated: " + @($results | Where-Object status -eq 'generated_unreviewed').Count)
