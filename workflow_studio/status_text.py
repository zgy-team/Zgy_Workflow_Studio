"""Presentation-only translations for workflow states; raw task logs stay intact."""
STATES={"running":"执行中","succeeded":"执行完成","failed":"执行失败","unknown":"结果待核对","cancelled":"已停止","cancelling":"正在停止"}
MESSAGES={"Workflow started":"工作流已开始","All planned tasks verified":"所有任务已完成，输出已验证","Source changed after preflight":"源场景在预检后发生变化","Output collision after preflight":"输出路径在预检后被占用","Cancel current task; skip rest":"正在取消当前任务，跳过剩余任务","Workflow stopped; completed outputs retained":"工作流已停止，已完成输出保留","Ledger unavailable":"运行记录不可用"}
def workflow_status(state,message):
    return STATES.get(state,state)+" · "+MESSAGES.get(message,message)
