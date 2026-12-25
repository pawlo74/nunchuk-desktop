#pragma once
#include "LabSession.h"
#include "LabVault.h"
#include <QDialog>
#include <QVBoxLayout>
#include <QPushButton>
#include <QLabel>
#include <QCheckBox>
#include <QLineEdit>
#include <QFutureWatcher>
#include <QtConcurrent/QtConcurrentRun>
#include <QSettings>
#include <QStandardPaths>
#include <QMessageBox>

namespace LabVault {
class Prompt : public QDialog {
public:
    bool busy=false;
    void reject() override { if(!busy) QDialog::reject(); }
};
inline bool prompt(Vault vault,bool manage) {
    QSettings prefs;
    bool active=vault.exists();
    if(!active && prefs.value("LabVault/required",false).toBool()) {
        QMessageBox::critical(nullptr,"Nunchuk Lab","Missing lab-key.db. Restore the complete Lab profile before opening.");
        return false;
    }
    if(!active && !manage && prefs.value("LabVault/deferred",false).toBool()) return true;
    bool setup=!active || manage;
    Prompt dialog;
    dialog.setWindowTitle("Nunchuk Lab");
    dialog.setMinimumWidth(410);
    auto layout=new QVBoxLayout(&dialog);
    layout->setContentsMargins(24,24,24,24);
    layout->setSpacing(12);
    layout->addWidget(new QLabel(!active?"<h2>Set startup password</h2>":manage?
        "<h2>Manage startup password</h2>":"<h2>Unlock Nunchuk Lab</h2>"));
    auto field=[&](QString label){
        auto edit=new QLineEdit;
        edit->setPlaceholderText(label);
        edit->setEchoMode(QLineEdit::Password);
        edit->setMinimumHeight(32);
        layout->addWidget(edit);
        return edit;
    };
    auto old=field("Current password");
    old->setVisible(active);
    auto next=field("New password (at least 12 characters)");
    auto confirm=field("Repeat new password");
    next->setVisible(setup);
    confirm->setVisible(setup);
    auto backup=new QCheckBox("I have a verified independent wallet backup.");
    layout->addWidget(backup);
    backup->setVisible(setup);
    auto info=new QLabel;
    info->setWordWrap(true);
    layout->addWidget(info);
    if(setup) info->setText("Encrypts guest wallet, signer and chat databases. No password reset. Keep lab-key.db with the protected profile.");
    auto submit=new QPushButton(!active?"Set password and open":manage?"Change password":"Unlock");
    submit->setDefault(true);
    layout->addWidget(submit);
    auto secondary=new QPushButton(active?"Turn off password and decrypt…":"Continue without protection…");
    secondary->setAutoDefault(false);
    layout->addWidget(secondary);
    secondary->setVisible(setup);
    QFutureWatcher<QByteArray> watcher;
    QObject::connect(&watcher,&QFutureWatcher<QByteArray>::finished,&dialog,[&]{
        dialog.busy=false;
        dialog.setEnabled(true);
        try {
            labDatabaseKey()=watcher.result();
            prefs.setValue("LabVault/required",!labDatabaseKey().isEmpty());
            prefs.setValue("LabVault/deferred",labDatabaseKey().isEmpty());
            prefs.sync();
            dialog.accept();
        } catch(...) {
            if(!active && vault.exists()) {
                QMessageBox::critical(&dialog,"Nunchuk Lab","Setup interrupted. Reopen Lab with the new password to resume. Keep all profile files.");
                dialog.reject();
                return;
            }
            info->setText("Check the password and database files. Close any other Lab instance and retry. No wallet was opened.");
            (active?old:next)->setFocus();
        }
    });
    auto start=[&](Vault::Action action){
        if(dialog.busy) return;
        if(active && old->text().isEmpty()){info->setText("Enter the current password.");return;}
        if(action==Vault::Enable || action==Vault::Change){
            if(next->text().trimmed().size()<12 || next->text()!=confirm->text()){
                info->setText("Use at least 12 characters and enter the same password twice.");return;
            }
        }
        if(action!=Vault::Unlock && !backup->isChecked()){info->setText("Confirm your backup first.");return;}
        dialog.busy=true;
        info->setText(action==Vault::Unlock?"Unlocking…":"Verifying databases… Please keep Lab open.");
        dialog.setEnabled(false);
        watcher.setFuture(QtConcurrent::run([vault,action,a=old->text().toUtf8(),b=next->text().toUtf8()]{
            return vault.run(action,a,b);
        }));
        old->clear();next->clear();confirm->clear();
    };
    QObject::connect(submit,&QPushButton::clicked,&dialog,[&]{
        start(!active?Vault::Enable:manage?Vault::Change:Vault::Unlock);
    });
    QObject::connect(secondary,&QPushButton::clicked,&dialog,[&]{
        if(QMessageBox::question(&dialog,"Nunchuk Lab",active?
            "Decrypt guest databases and remove startup protection?":"Open without a startup password?",
            QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes) return;
        if(active) start(Vault::Disable);
        else {
            prefs.setValue("LabVault/deferred",true);
            dialog.accept();
        }
    });
    (active?old:next)->setFocus();
    return dialog.exec()==QDialog::Accepted;
}
}
