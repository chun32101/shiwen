# Rebuild the optional Windows launcher and local OCR reader with .NET Framework.
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
Add-Type -AssemblyName System.Drawing
$image=[System.Drawing.Bitmap]::new(128,128)
$g=[System.Drawing.Graphics]::FromImage($image)
$g.SmoothingMode=[System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
$g.ScaleTransform(2.66,2.66)
$green=[System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#077763'))
$mint=[System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#a7edd1'))
$gold=[System.Drawing.SolidBrush]::new([System.Drawing.ColorTranslator]::FromHtml('#ffd78a'))
$path=[System.Drawing.Drawing2D.GraphicsPath]::new()
$path.AddArc(0,0,26,26,180,90)
$path.AddArc(22,0,26,26,270,90)
$path.AddArc(22,22,26,26,0,90)
$path.AddArc(0,22,26,26,90,90)
$path.CloseFigure()
$g.FillPath($green,$path)
$g.FillPolygon([System.Drawing.Brushes]::White,[System.Drawing.Point[]]@([System.Drawing.Point]::new(9,14),[System.Drawing.Point]::new(23,20),[System.Drawing.Point]::new(39,12),[System.Drawing.Point]::new(23,27)))
$g.FillPolygon($mint,[System.Drawing.Point[]]@([System.Drawing.Point]::new(9,22),[System.Drawing.Point]::new(23,29),[System.Drawing.Point]::new(39,15),[System.Drawing.Point]::new(29,29),[System.Drawing.Point]::new(23,35)))
$g.FillEllipse($gold,21,9,6,6)
$icon=[System.Drawing.Icon]::FromHandle($image.GetHicon())
$writer=[System.IO.File]::Create((Join-Path $PSScriptRoot "mark.ico"))
try { $icon.Save($writer) } finally { $writer.Dispose(); $icon.Dispose(); $g.Dispose(); $image.Dispose() }
$fw='C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$wm='C:\Windows\System32\WinMetadata'
$name=([string][char]0x62fe)+[char]0x6587+'.exe'
& "$fw\csc.exe" /nologo /utf8output /win32icon:mark.ico /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:..\$name" /reference:System.Windows.Forms.dll /reference:System.Runtime.dll "/reference:$wm\Windows.Foundation.winmd" "/reference:$wm\Windows.Media.winmd" "/reference:$wm\Windows.Graphics.winmd" "/reference:$wm\Windows.Globalization.winmd" "/reference:$wm\Windows.Storage.winmd" Launcher.cs
if ($LASTEXITCODE -ne 0) { throw 'Launcher build failed.' }
$view='wordview'
& "$fw\csc.exe" /nologo /utf8output /win32icon:mark.ico /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:$view\ReaderWindow.exe" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/reference:$view\Microsoft.Web.WebView2.Core.dll" "/reference:$view\Microsoft.Web.WebView2.WinForms.dll" "$view\ReaderWindow.cs"
if ($LASTEXITCODE -ne 0) { throw 'Article reader build failed.' }
