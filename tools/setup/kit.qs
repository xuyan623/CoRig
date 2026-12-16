// Per-user shortcuts. Keep other editions and project shortcuts separate.
function Component() {}

Component.prototype.createOperations = function() {
    component.createOperations()
    if (installer.value("CreateShortcuts", "true") === "true") {
        var menu = "@UserStartMenuProgramsPath@/CoRig Desktop"
        component.addOperation("CreateShortcut", "@TargetDir@/corig.exe", menu + "/CoRig.lnk",
                               "workingDirectory=@TargetDir@", "iconPath=@TargetDir@/corig.exe")
        component.addOperation("CreateShortcut", "@TargetDir@/corig.exe", "@DesktopDir@/CoRig Desktop.lnk",
                               "workingDirectory=@TargetDir@", "iconPath=@TargetDir@/corig.exe")
    }
}
