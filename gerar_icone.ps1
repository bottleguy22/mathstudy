$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

$webDir = Join-Path $PSScriptRoot "web"
if (-not (Test-Path $webDir)) { New-Item -ItemType Directory -Path $webDir | Out-Null }

$icoPath = Join-Path $webDir "icon.ico"
$pngPath = Join-Path $webDir "icon-256.png"

function New-RoundedRectPath([float]$x, [float]$y, [float]$w, [float]$h, [float]$r) {
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $r * 2
    $path.AddArc($x, $y, $d, $d, 180, 90)
    $path.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
    $path.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90)
    $path.AddArc($x, $y + $h - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

function Render-IconBytes([int]$s) {
    $bmp = New-Object System.Drawing.Bitmap($s, $s, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.Clear([System.Drawing.Color]::Transparent)

    $pad = [float]($s * 0.05)
    $bw = [float][Math]::Max(1.0, $s * 0.045)
    $rectW = [float]($s - 2 * $pad)
    $radius = [float]($s * 0.22)
    $path = New-RoundedRectPath $pad $pad $rectW $rectW $radius

    # Fundo azul-petróleo escuro + gradiente suave (cores do brand-mark)
    $c1 = [System.Drawing.Color]::FromArgb(255, 58, 66, 78)
    $c2 = [System.Drawing.Color]::FromArgb(255, 25, 40, 62)
    $p1 = New-Object System.Drawing.PointF(0, 0)
    $p2 = New-Object System.Drawing.PointF([float]$s, [float]$s)
    $brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush($p1, $p2, $c1, $c2)
    $g.FillPath($brush, $path)

    # Borda Khaki Light (#C4B27D)
    $pen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(215, 196, 178, 125), $bw)
    $g.DrawPath($pen, $path)

    # Símbolo de integral (U+222B)
    $fontName = "Cambria"
    $testFont = New-Object System.Drawing.Font($fontName, 12)
    if ($testFont.Name -ne $fontName) { $fontName = "Georgia" }
    $testFont.Dispose()

    $fontSize = [float]($s * 0.62)
    $font = New-Object System.Drawing.Font($fontName, $fontSize, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $textBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 196, 178, 125))
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = [System.Drawing.StringAlignment]::Center
    $sf.LineAlignment = [System.Drawing.StringAlignment]::Center
    $sf.FormatFlags = [System.Drawing.StringFormatFlags]::NoClip
    $textRect = New-Object System.Drawing.RectangleF(0, [float]($s * 0.01), [float]$s, [float]($s * 0.98))
    $g.DrawString([string][char]0x222B, $font, $textBrush, $textRect, $sf)

    if ($s -eq 256) {
        $bmp.Save($pngPath, [System.Drawing.Imaging.ImageFormat]::Png)
    }

    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    [byte[]]$bytes = $ms.ToArray()

    $ms.Dispose(); $sf.Dispose(); $textBrush.Dispose(); $font.Dispose()
    $pen.Dispose(); $brush.Dispose(); $path.Dispose(); $g.Dispose(); $bmp.Dispose()
    return $bytes
}

$sizes = @(16, 24, 32, 48, 64, 128, 256)
$frames = New-Object 'System.Collections.Generic.List[byte[]]'
foreach ($sz in $sizes) {
    $frames.Add((Render-IconBytes $sz))
}

$fs = [System.IO.File]::Create($icoPath)
$bwOut = New-Object System.IO.BinaryWriter($fs)
$bwOut.Write([uint16]0)
$bwOut.Write([uint16]1)
$bwOut.Write([uint16]$sizes.Count)

$offset = 6 + (16 * $sizes.Count)
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $sz = $sizes[$i]
    $data = $frames[$i]
    $dim = if ($sz -ge 256) { [byte]0 } else { [byte]$sz }
    $bwOut.Write([byte]$dim)
    $bwOut.Write([byte]$dim)
    $bwOut.Write([byte]0)
    $bwOut.Write([byte]0)
    $bwOut.Write([uint16]1)
    $bwOut.Write([uint16]32)
    $bwOut.Write([uint32]$data.Length)
    $bwOut.Write([uint32]$offset)
    $offset += $data.Length
}
foreach ($data in $frames) {
    $bwOut.Write($data)
}
$bwOut.Close()
$fs.Dispose()

Write-Host "Icones criados com sucesso:"
Write-Host " - $icoPath"
Write-Host " - $pngPath"