"""Current-user installation preferences, shell registration and maintenance dialogs."""
import ctypes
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
    try:
        parent = winreg.OpenKey(HKCU,BASE)
    except FileNotFoundError:
        return fallback
    with parent:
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
        values=dict(DisplayName="CoRig",DisplayVersion=version,Publisher="xuyan623",
                    InstallLocation=str(root),DisplayIcon=str(exe),UninstallString=f'"{exe}" uninstall --gui')
        if remove:
            # A key name alone never proves ownership of the current registration.
            try:
                with winreg.OpenKey(HKCU,keyname) as key:
                    if winreg.QueryInfoKey(key)[:2]!=(0,len(values)): return
                    if any(winreg.QueryValueEx(key,k)!=(v,winreg.REG_SZ) for k,v in values.items()): return
                winreg.DeleteKey(HKCU,keyname)
            except FileNotFoundError: pass
        else:
            with winreg.CreateKey(HKCU,keyname) as key:
                for name,value in values.items():
                    winreg.SetValueEx(key,name,0,winreg.REG_SZ,value)


def maintenance(root, version, *, confirm=False, newer=False, matching=False, skills=False, settings=False):
    """Shared Setup and removal choices. Closing the form never applies an operation."""
    words=strings()
    response=desktop.shell(r"""
Add-Type -AssemblyName System.Windows.Forms
[Windows.Forms.Application]::EnableVisualStyles()
$form=New-Object Windows.Forms.Form
$form.Text="CoRig  ·  "+$env:RIG_TITLE
$form.Font=New-Object Drawing.Font("Segoe UI",10)
$form.AutoScaleMode="Font"
$form.StartPosition="CenterScreen"
$form.FormBorderStyle="FixedDialog"
$form.MaximizeBox=$false
$form.ClientSize=New-Object Drawing.Size(562,302)
function Field($type,$label,$x,$y,$width,$height){
    $c=New-Object ("Windows.Forms."+$type)
    $c.SetBounds($x,$y,$width,$height)
    $c.Text=$label
    $form.Controls.Add($c)
    return $c
}
$title=Field Label ("CoRig  "+$env:RIG_VERSION) 20 16 520 24
$path=Field TextBox $env:RIG_ROOT 20 46 520 28
$path.ReadOnly=$true
$description=Field Label $env:RIG_DESCRIPTION 20 86 522 74
$description.UseMnemonic=$false
$cancel=Field Button $env:RIG_CANCEL 20 246 102 35
$cancel.DialogResult="Cancel"
$form.CancelButton=$cancel
$form.AcceptButton=$cancel
$remove=Field Button $env:RIG_REMOVE 390 246 150 35
$remove.DialogResult="Yes"
if($env:RIG_CONFIRM -eq "True"){
    $skills=Field CheckBox $env:RIG_SKILLS 20 162 520 28
    $settings=Field CheckBox $env:RIG_SETTINGS 20 194 520 28
    $skills.Checked=$env:RIG_CLEAN_SKILLS -eq "True"
    $settings.Checked=$env:RIG_CLEAN_SETTINGS -eq "True"
}else{
    $update=Field Button $env:RIG_UPDATE 130 246 90 35
    $update.Enabled=$env:RIG_NEWER -eq "True"
    $update.DialogResult="OK"
    $repair=Field Button $env:RIG_REPAIR 228 246 154 35
    $repair.Enabled=$env:RIG_MATCHING -eq "True"
    $repair.DialogResult="Retry"
}
$choice=$form.ShowDialog().ToString()
if($choice -in "Yes","OK","Retry"){
    @{choice=$choice;skills=[bool]$skills.Checked;settings=[bool]$settings.Checked}|ConvertTo-Json -Compress
}
""",ROOT=root,VERSION=version,CONFIRM=confirm,NEWER=newer,MATCHING=matching,
        TITLE=words["setup_remove" if confirm else "kit_updates"],CANCEL=words["maint_cancel"],
        DESCRIPTION=words["maint_scope" if confirm else "maint_fix_hint"],UPDATE=words["maint_update"],
        REPAIR=words["maint_repair"],REMOVE=words["setup_remove"],SKILLS=words["maint_skills"],
        SETTINGS=words["maint_settings"],CLEAN_SKILLS=skills,CLEAN_SETTINGS=settings)
    if not response: return None
    result=json.loads(response)
    if confirm and result["choice"]!="Yes": return None
    return result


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
