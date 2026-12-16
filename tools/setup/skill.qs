// Skills belong to the user and can be updated from another kit after uninstall.
function Component() {}

Component.prototype.createOperations = function() {
    component.createOperations()
    component.addOperation("Execute", "@TargetDir@/corig.exe", "skill", "update")
}
