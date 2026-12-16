"""Current-user installation preferences, shell registration and maintenance dialogs."""
import ctypes
import os
from pathlib import Path
import json
import winreg
import desktop
import languages
import user_path

BASE = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
HKCU = winreg.HKEY_CURRENT_USER


def strings():
    return languages.dictionary(languages.BASE,languages.resolve(languages.selected()))


def dialog(text,flags=0):
    return ctypes.windll.user32.MessageBoxW(None,text,"CoRig",flags|0x10000)


def default_target(fallback):
    """Prefer an existing user installation when the offline setup is opened."""
    with winreg.CreateKey(HKCU,BASE) as parent:
        for i in range(winreg.QueryInfoKey(parent)[0]):
            try:
                with winreg.OpenKey(parent,winreg.EnumKey(parent,i)) as key:
                    if winreg.QueryValueEx(key,"DisplayName")[0] not in ("CoRig","CoRig Desktop"):
                        continue
                    folder=Path(winreg.QueryValueEx(key,"InstallLocation")[0])
                    if (folder/"corig.exe").is_file() and ((folder/"installation.json").is_file()
                            or (folder/"CoRigMaintenance.exe").is_file()):
                        return folder
            except FileNotFoundError:
                continue
    return fallback


def registration(root):
    """Match by executable and exact location, never by display name alone."""
    with winreg.OpenKey(HKCU,BASE) as parent:
        for i in range(winreg.QueryInfoKey(parent)[0]):
            name=winreg.EnumKey(parent,i)
            try:
                with winreg.OpenKey(parent,name) as key:
                    folder=Path(winreg.QueryValueEx(key,"InstallLocation")[0])
                    cmd=winreg.QueryValueEx(key,"UninstallString")[0]
                    if folder==root and cmd.startswith('"'+str(root/"CoRigMaintenance.exe")+'"'):
                        return name
            except FileNotFoundError:
                continue


def configure(root,version,prefs,remove=False):
    """Only undo links and PATH entries that point at this installation."""
    exe=root/"corig.exe"
    if prefs["path"]:
        user_path.change("remove" if remove else "add",root)
    if prefs["shortcut"]:
        desktop.shell(r"""
$w=New-Object -ComObject WScript.Shell
foreach($link in @((Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'CoRig Desktop.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'CoRig Desktop\CoRig.lnk'))){
    $l=$w.CreateShortcut($link)
    if((Test-Path -LiteralPath $link) -and $l.TargetPath -ne $env:RIG_EXE){continue}
    if($env:RIG_ACTION -eq 'remove'){
        if($l.TargetPath -eq $env:RIG_EXE){[IO.File]::Delete($link)}
    }else{
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($link))|Out-Null
        $l.TargetPath=$env:RIG_EXE
        $l.WorkingDirectory=$env:RIG_ROOT
        $l.IconLocation=$env:RIG_EXE
        $l.Save()
    }
}""",EXE=exe,ROOT=root,ACTION="remove" if remove else "add")
    if prefs["register"]:
        from hashlib import sha256
        keyname=BASE+"\\CoRig-"+sha256(str(root).lower().encode()).hexdigest()[:16]
        if remove:
            try: winreg.DeleteKey(HKCU,keyname)
            except FileNotFoundError: pass
        else:
            with winreg.CreateKey(HKCU,keyname) as key:
                for name,value in dict(DisplayName="CoRig",DisplayVersion=version,Publisher="xuyan623",
                        InstallLocation=str(root),DisplayIcon=str(exe),UninstallString=f'"{exe}" uninstall --gui').items():
                    winreg.SetValueEx(key,name,0,winreg.REG_SZ,value)


def setup(options):
    """Pass user input as data to an offline Windows Forms dialog."""
    words=strings()
    response=desktop.shell(r"""
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$form=New-Object Windows.Forms.Form
$form.Text='CoRig   '+$env:RIG_VERSION
$form.ClientSize=New-Object Drawing.Size(484,288)
$form.StartPosition='CenterScreen'
$form.FormBorderStyle='FixedDialog'
$form.MaximizeBox=$false
$form.BackColor=[Drawing.Color]::FromArgb(24,32,42)
$form.ForeColor=[Drawing.Color]::White
$form.Font=New-Object Drawing.Font('Segoe UI',10)
function Add-Field($type,$label,$x,$y,$width){
    $c=New-Object ('Windows.Forms.'+$type)
    $c.SetBounds($x,$y,$width,32)
    $c.Text=$label
    $form.Controls.Add($c)
    return $c
}
$path=Add-Field TextBox $env:RIG_TARGET 20 22 390
$browse=Add-Field Button '…' 417 18 46
$browse.Add_Click({
    $d=New-Object Windows.Forms.FolderBrowserDialog
    if($d.ShowDialog() -eq 'OK'){$path.Text=$d.SelectedPath}
})
$data=Add-Field TextBox $env:RIG_DATA 20 64 390
$choose=Add-Field Button '…' 417 60 46
$tip=New-Object Windows.Forms.ToolTip
$tip.SetToolTip($data,$env:RIG_STORAGE)
$path.Add_TextChanged({$data.Text=$path.Text.TrimEnd('\')+'-data'})
$choose.Add_Click({
    $d=New-Object Windows.Forms.FolderBrowserDialog
    $d.Description=$env:RIG_STORAGE
    if($d.ShowDialog() -eq 'OK'){$data.Text=$d.SelectedPath}
})
$a=Add-Field CheckBox $env:RIG_LINK 20 105 439
$b=Add-Field CheckBox $env:RIG_PATH 20 141 439
$c=Add-Field CheckBox $env:RIG_SKILL 20 177 439
$a.Checked=$b.Checked=$c.Checked=$true
$go=Add-Field Button $env:RIG_INSTALL 295 229 168
$go.BackColor=[Drawing.Color]::FromArgb(11,119,111)
$go.DialogResult='OK'
$form.AcceptButton=$go
if($form.ShowDialog() -eq 'OK'){
    @{path=$path.Text;data=$data.Text;shortcut=$a.Checked;add_path=$b.Checked;skill=$c.Checked}|ConvertTo-Json -Compress
}""",VERSION=(languages.BASE/"VERSION").read_text().strip(),TARGET=options.path,
        DATA=str(options.path)+"-data",STORAGE=words["storage_data"],LINK=words["setup_link"],PATH=words["setup_path"],SKILL=words["skill"],INSTALL=words["setup_install"])
    if not response: return False
    values=json.loads(response)
    if not values["path"].strip(): raise ValueError("Missing installation directory")
    options.path=Path(values.pop("path"))
    options.data=Path(values.pop("data"))
    vars(options).update(values)
    return True
