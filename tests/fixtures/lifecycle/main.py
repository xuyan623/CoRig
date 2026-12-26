from corig import App, ui

app = App('Lifecycle probe')
count = {'ticks': 0, 'closed': 0, 'shown': 0}
ticks = ui.value('Ticks', name='ticks', value='0')
observer_ticks = ui.value('Observed ticks', name='observed_ticks', value='0')
observer = app.secondary('observer')

def advance():
    count['ticks'] += 1
    ticks.update(str(count['ticks']))
    observer_ticks.update(str(count['ticks']))

tick = ui.button('Tick', name='tick')
tick.on_click(advance)

observe_show = ui.button('Observe show', name='observe_show')
observe_show.on_click(lambda: (count.__setitem__('shown', count['shown'] + 1), observer.show()))

observe_hide = ui.button('Observe hide', name='observe_hide')
observe_hide.on_click(observer.hide)

observe_close = ui.button('Observe close', name='observe_close')
observe_close.on_click(lambda: (count.__setitem__('closed', count['closed'] + 1), observer.close()))

window = ui.window('observer', ui.column(ui.value('Observer', name='observer_title', value='Separate view'), observer_ticks), title='Observer', width=420, height=320)
app.show(ui.Form(ui.column(ui.value('Lifecycle probe', name='heading', value='Main'), ticks, tick, observe_show, observe_hide, observe_close), window))
ticker = app.every(0.1, advance)
ticker.start()
app.run()
