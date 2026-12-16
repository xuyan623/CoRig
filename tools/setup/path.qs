// The IFW operation owns only this PATH entry and undoes it on removal.
function Component() {}

Component.prototype.createOperations = function() {
    component.createOperations()
    var python = "@TargetDir@/runtime/python.exe"
    var script = "@TargetDir@/sdk/user_path.py"
    component.addOperation("Execute", python, "-I", "-B", script, "add",
                           "UNDOEXECUTE", python, "-I", "-B", script, "remove")
}
