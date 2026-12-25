#include "../app/LabPassword.h"
#include "../app/LabVault.h"
#include <QCoreApplication>
using namespace LabVault;
int main(int argc,char **argv){
 QCoreApplication app(argc,argv);
 QTemporaryDir dir;
 check(dir.isValid());
 Vault v{dir.path()};
 int stage=0;
 try{
 for(auto f:{"mainnet/wallets/12345678","testnet/signers/12345678","mainnet/room"}){
    auto file=dir.filePath(f);
    check(QDir().mkpath(QFileInfo(file).absolutePath()));
    Db db(file,{},true);
    db.exec("CREATE TABLE test(t TEXT); INSERT INTO test VALUES('fixture'); PRAGMA user_version=7");
 }
 check(v.files().size()==3);
 stage=1;
 auto key=v.run(Vault::Enable,{},"fixture-1");
 stage=2;
 for(auto f:v.files()){
    check(!Vault::plain(f));
    check(Db(f,key).value("SELECT t FROM test")=="fixture");
 }
 auto reject=[&](QByteArray s){try{v.run(Vault::Unlock,s);}catch(Failure&){return;} throw Failure{};};
 reject("wrong");
 stage=3;
 check(v.run(Vault::Change,"fixture-1","fixture-2")==key);
 reject("fixture-1");
 check(v.run(Vault::Unlock,"fixture-2")==key);
 stage=4;
 v.write("fixture-2",key,1);
 v.convert(v.files().first(),key,{});
 check(v.run(Vault::Unlock,"fixture-2")==key);
 stage=5;
 check(v.run(Vault::Disable,"fixture-2").isEmpty() && !v.exists());
 for(auto f:v.files())check(Db(f,{}).value("SELECT t FROM test")=="fixture");
 stage=6;
 auto file=v.files().first();
 QFile bad(file);
 check(bad.open(QIODevice::WriteOnly|QIODevice::Truncate));
 check(bad.write("broken")==6);
 bad.close();
 bool rejected=false;
 try { v.run(Vault::Enable,{},"fixture-3"); } catch(Failure&){rejected=true;}
 check(rejected && !v.exists());
 check(bad.open(QIODevice::ReadOnly) && bad.readAll()=="broken");
 puts("PASS");
 }catch(...){printf("FAIL stage %d\n",stage);return 1;}
}
