[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Title,
    [int]$Left = 100,
    [int]$Top = 100,
    [double]$Scale = 1.0,
    [switch]$Duplicate,
    [switch]$Disabled
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework
[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" Width="520" Height="300"
 WindowStartupLocation="Manual" ResizeMode="CanResize">
 <StackPanel x:Name="Panel" Margin="24">
  <TextBlock Text="ASHER disposable UIA demo" FontSize="22" Margin="0,0,0,16"/>
  <CheckBox x:Name="DemoCheck" Content="Enable demonstration" AutomationProperties.AutomationId="demo.enabled"/>
  <TextBlock x:Name="Status" Text="Unchecked" Margin="0,16,0,0"/>
  <TextBlock Text="No files, messages, settings or credentials are changed." TextWrapping="Wrap" Margin="0,16,0,0"/>
 </StackPanel>
</Window>
'@
$reader = New-Object System.Xml.XmlNodeReader $xaml
$window = [Windows.Markup.XamlReader]::Load($reader)
$window.Title = $Title
$window.Left = $Left
$window.Top = $Top
$panel = $window.FindName('Panel')
$panel.LayoutTransform = New-Object Windows.Media.ScaleTransform $Scale, $Scale
$checkbox = $window.FindName('DemoCheck')
$status = $window.FindName('Status')
$checkbox.IsEnabled = -not $Disabled
$checkbox.Add_Checked({
    $status.Text = 'Checked; layout moved and label renamed'
    # Deliberately move the window AND control after the first action. This is
    # self-owned demo behavior, never positioning another application's window.
    $window.Left += 120
    $window.Top += 80
    $checkbox.Margin = New-Object Windows.Thickness 55, 20, 0, 0
    $checkbox.Content = 'Renamed demonstration option'
})
$checkbox.Add_Unchecked({ $status.Text = 'Unchecked after semantic re-resolution' })
if ($Duplicate) {
    $second = New-Object Windows.Controls.CheckBox
    $second.Content = 'Duplicate selector must be refused'
    [Windows.Automation.AutomationProperties]::SetAutomationId($second, 'demo.enabled')
    $panel.Children.Add($second) | Out-Null
}
# Bounded lifetime and no on-disk output from the demo application.
$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromSeconds(60)
$timer.Add_Tick({ $timer.Stop(); $window.Close() })
$timer.Start()
$window.Add_ContentRendered({ $window.Activate() | Out-Null })
$window.ShowDialog() | Out-Null
