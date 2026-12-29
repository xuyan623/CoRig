// Public capability inventory. Signatures and complete recipes come from Python.
package knowledge

#Development: {
    intent: #Text
    params: {[string]: #Text}
    returns: #Text
    constraints: #Text
    example: #Text
    verify: #Text
    state?: #Text
    events?: #Text
    lifecycle?: #Text
    threading?: #Text
    composition?: #Text
    layout?: #Text
    interaction?: #Text
    errors?: #Text
}
controlMethods: [string]: #Text
#Editable: #Development & {events: #Text, interaction: #Text}
#Connection: #Development & {events: #Text, errors: #Text, lifecycle: #Text}
#Stream: #Development & {state: #Text, threading: #Text, lifecycle: #Text}
#Transaction: #Stream & {composition: #Text}
#RequestReply: #Stream & {errors: #Text}
#Application: #RequestReply & {events: #Text}
#SimulationPort: #Development & {threading: #Text, lifecycle: #Text, errors: #Text}
#Delivery: #Development & {errors: #Text, lifecycle: #Text}

domains: [#Name]: {
    title: #Text
    contracts: [string]: #Development
}

#Text: string & =~"\\S"
#Name: string & =~"^[a-zA-Z][a-zA-Z0-9_]*$"
#Decision: {
    question: #Text
    actions: {[#Name]: #Text}
    branches: [{when: bool, action: #Name}, {when: bool, action: #Name}]
}
#Capability: {
    goal: #Text
    keywords: [#Text, ...#Text]
    parameters: [#Name, ...#Name]
    related: [#Text, ...#Text]
    decision: #Decision
    exercise: #Name
    verify: #Text
}

guides: [#Name]: #Capability
