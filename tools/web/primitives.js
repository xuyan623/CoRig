const icons={follow:'crosshair',fft:'chart-no-axes-combined',hold:'pause',export:'download',
  reset_camera:'rotate-ccw',projection:'box',send:'send',clear:'brush',list_ports:'refresh-cw',
  clear_counts:'rotate-ccw',connect:'plug',periodic_stop:'timer-off',cancel_file:'file-x',
  next_page:'chevron-right',previous_page:'chevron-left'}
export function button(parent,label,fn){
  const icon=icons[label]
  const title=rigUI.t(label,'')?'@tr:'+label:label.replaceAll('_',' ')
  const b=add(parent,'button','',icon?'':title)
  if(icon)rigUI.action(b,icon,'@tr:'+label)
  b.onclick=fn
  return b
}
