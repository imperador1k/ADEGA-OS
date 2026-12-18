const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
let rule
vm.runInNewContext(fs.readFileSync(__dirname+'/48-adega-rc8.rules','utf8'),{polkit:{addRule:r=>rule=r,Result:{YES:true}}})
const seat={active:true,local:true,seat:"seat0",user:"adega-kiosk",session:"c1"}
for(const id of ["org.freedesktop.login1.power-off","org.freedesktop.NetworkManager.enable-disable-wifi"]){
 assert.equal(rule({id},seat),true)
 for(const diff of [{active:false},{seat:'seat1'},{local:false},{session:null},{user:'other'}])
  assert.equal(rule({id},{...seat,...diff}),undefined)
}
for(const id of ["org.freedesktop.NetworkManager.settings.modify.system","org.freedesktop.login1.reboot-ignore-inhibit","org.freedesktop.policykit.exec","org.freedesktop.systemd1.manage-units"])assert.equal(rule({id},seat),undefined)
