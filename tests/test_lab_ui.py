"""Run with Python and Qt 6 qmltestrunner on PATH. No account or RPC access."""
from pathlib import Path
import subprocess
import tempfile
import sys

base=Path(__file__).resolve().parents[1]/'Qml/Components/RightPannel/Setting'
currency=(base/'QSettingLocalCurrency.qml').read_text(encoding='utf-8')
network=(base/'QSettingNetworkSettings.qml').read_text(encoding='utf-8')
body=currency[currency.index('        Controls.TextField {'):currency.rindex('    }')].replace('ProfileSetting','profile')
ports=network[network.index('    function rpcPort'):network.index('    readonly property bool anyChanged:')].replace('NUNCHUCKTYPE.MAIN','0').replace('NUNCHUCKTYPE.TESTNET','1').replace('NUNCHUCKTYPE.SIGNET','2')
qml=('''import QtQuick
import QtQuick.Controls as Controls
import QtTest
Item {
 width: 700; height: 810
 QtObject {id: devselection; property int primaryServer: 1}
 QtObject {id: corerpcport; property string textInputted: "18332"}
 QtObject {id: profile; property int currencyIndex: 0
 property var currencies: [{currency:"GBP",displayName:"British Pound (GBP)"},{currency:"USD",displayName:"United States Dollar (USD)"},{currency:"PLN",displayName:"Polish Zloty (PLN)"}]
 function setCurrency(c) { currencyIndex = currencies.findIndex(it => it.currency === c) }
 }
'''+ports+' Column {width:640;height:800;spacing:12\n'+body+'''
 }
 TestCase {
 name:"Lab"
 when: windowShown
 function test_ports() {
  selectNetwork(0);compare(corerpcport.textInputted,"8332")
  selectNetwork(2);compare(corerpcport.textInputted,"38332")
  selectNetwork(1);compare(corerpcport.textInputted,"18332")
  corerpcport.textInputted="9876";selectNetwork(0);compare(corerpcport.textInputted,"9876")
 }
 function test_currency(){
  compare(results.count,3)
  search.text=" plN ";compare(results.count,1);search.accepted();compare(profile.currencyIndex,2)
  search.text="pOuNd";compare(results.count,1);search.accepted();compare(profile.currencyIndex,0)
  search.text="xyz";compare(results.count,0);search.accepted();compare(profile.currencyIndex,0)
  search.text="";compare(results.count,3)
  search.text="usd";tryVerify(()=>results.itemAtIndex(0)!==null)
  mouseClick(results.itemAtIndex(0));compare(profile.currencyIndex,1)
 }
 }
}''')

with tempfile.TemporaryDirectory() as work:
    (Path(work)/'tst_Lab.qml').write_text(qml, encoding='utf-8')
    runner = sys.argv[1] if len(sys.argv) > 1 else 'qmltestrunner'
    subprocess.run([runner, '-platform', 'offscreen', '-input', work], check=True)
