#include <QApplication>
#include <QTimer>
#include "../app/LabPassword.h"
using namespace LabVault;
int main(int argc,char **argv){
 qputenv("QT_QPA_PLATFORM","offscreen");
 QApplication app(argc,argv);
 app.setQuitOnLastWindowClosed(false);
 QTemporaryDir temp;
 check(temp.isValid());
 app.setOrganizationName("LabSyntheticTests");
 app.setApplicationName("Prompt");
 QSettings::setDefaultFormat(QSettings::IniFormat);
 QSettings::setPath(QSettings::IniFormat,QSettings::UserScope,temp.path());
 Vault v{temp.path()};
 auto attempt=[&](int mode){
    QTimer poll;
    bool submitted=false;
    QObject::connect(&poll,&QTimer::timeout,[&]{
        auto w=QApplication::activeModalWidget();
        if(!w || !w->isEnabled()) return;
        if(mode==0 || submitted) {w->close(); return;}
        for(auto f:w->findChildren<QLineEdit*>()) if(f->isVisible())
            f->setText(mode==2?"invalid":"synthetic-test-only");
        w->findChild<QCheckBox*>()->setChecked(true);
        submitted=true;
        w->findChild<QPushButton*>()->click();
    });
    poll.start(40);
    return prompt(v,false);
 };
 QTimer::singleShot(90000,[]{std::exit(2);});
 check(!attempt(0) && !v.exists());
 check(attempt(1) && v.exists());
 auto key=labDatabaseKey();
 labDatabaseKey().clear();
 check(!attempt(2) && labDatabaseKey().isEmpty());
 check(attempt(3) && labDatabaseKey()==key);
 puts("PASS prompt");
}
