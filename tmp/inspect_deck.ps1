$ErrorActionPreference = 'Stop'
$path = (Resolve-Path -LiteralPath 'coe1_review.pptx').Path
$app = New-Object -ComObject PowerPoint.Application
$deck = $app.Presentations.Open($path, $true, $false, $false)
Write-Output "SLIDES=$($deck.Slides.Count) SIZE=$($deck.PageSetup.SlideWidth)x$($deck.PageSetup.SlideHeight)"
$start = [Math]::Max(1, $deck.Slides.Count - 3)
for ($i=$start; $i -le $deck.Slides.Count; $i++) {
  $slide = $deck.Slides.Item($i)
  Write-Output "SLIDE $i LAYOUT=$($slide.Layout)"
  foreach ($shape in $slide.Shapes) {
    $content = ''
    if ($shape.HasTextFrame -and $shape.TextFrame.HasText) { $content = $shape.TextFrame.TextRange.Text.Replace("`r", ' | ') }
    Write-Output "SHAPE name=$($shape.Name) type=$($shape.Type) box=$([math]::Round($shape.Left)),$([math]::Round($shape.Top)),$([math]::Round($shape.Width)),$([math]::Round($shape.Height)) text=$content"
  }
}
$deck.Close()
$app.Quit()
