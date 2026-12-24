$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$script:asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-WinOperation($op, $type) {
    $task = $script:asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $task.GetAwaiter().GetResult()
}
$engineType = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$lang = $engineType::AvailableRecognizerLanguages | Where-Object LanguageTag -like 'en-*' | Select-Object -First 1
$engine = if ($lang) { $engineType::TryCreateFromLanguage($lang) } else { $engineType::TryCreateFromUserProfileLanguages() }
if (!$engine) { throw 'OCR language unavailable' }
$stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream([IO.File]::OpenRead($env:DOCPULSE_OCR_IMAGE))
$decoderType = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime]
$decoder = Wait-WinOperation ($decoderType::CreateAsync($stream)) $decoderType
$bitmap = Wait-WinOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap, Windows.Foundation, ContentType=WindowsRuntime])
$result = Wait-WinOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime])
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$rows = foreach ($line in $result.Lines) {
    $words = foreach ($word in $line.Words) {
        $r = $word.BoundingRect
        @{text=$word.Text; box=@($r.Y,$r.X,$r.Bottom,$r.Right)}
    }
    @{words=@($words)}
}
ConvertTo-Json -InputObject @($rows) -Depth 6 -Compress
