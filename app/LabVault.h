#pragma once
#include <QDir>
#include <QTemporaryDir>
#include <QSaveFile>
#include <QRandomGenerator>
#include <memory>
#ifndef SQLITE_HAS_CODEC
#define SQLITE_HAS_CODEC 1
#endif
#include "../contrib/libnunchuk/contrib/sqlite/sqlcipher/sqlite3.h"

namespace LabVault {
struct Failure {};
inline void check(bool ok) { if (!ok) throw Failure{}; }
struct Db {
    std::unique_ptr<sqlite3, decltype(&sqlite3_close)> h{nullptr, sqlite3_close};
    Db(QString file, QByteArray key, bool create=false) {
        sqlite3 *p=nullptr;
        int rc=sqlite3_open_v2(file.toUtf8(), &p, SQLITE_OPEN_READWRITE |
                              (create ? SQLITE_OPEN_CREATE : 0), nullptr);
        h.reset(p);
        check(rc==SQLITE_OK);
        if (!key.isEmpty()) check(sqlite3_key(p,key.data(),key.size())==SQLITE_OK);
        exec("PRAGMA temp_store=MEMORY");
        check(!value("PRAGMA cipher_version").isEmpty());
        value("SELECT count(*) FROM sqlite_master");
    }
    void exec(QByteArray sql) {
        check(sqlite3_exec(h.get(),sql,nullptr,nullptr,nullptr)==SQLITE_OK);
    }
    QByteArray value(QByteArray sql, QList<QByteArray> args={}) {
        sqlite3_stmt *s=nullptr;
        check(sqlite3_prepare_v2(h.get(),sql,-1,&s,nullptr)==SQLITE_OK);
        std::unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> guard(s,sqlite3_finalize);
        int i=0;
        for (auto &a:args) check(sqlite3_bind_text(s,++i,a.constData(),a.size(),SQLITE_TRANSIENT)==SQLITE_OK);
        int rc=sqlite3_step(s);
        if(rc==SQLITE_DONE) return {};
        check(rc==SQLITE_ROW);
        QByteArray data(static_cast<const char*>(sqlite3_column_blob(s,0)),sqlite3_column_bytes(s,0));
        check(sqlite3_step(s)==SQLITE_DONE);
        return data;
    }
    void verify() {check(value("PRAGMA integrity_check")=="ok");}
};
inline void replace(QString src, QString dst) {
    QFile in(src);
    QSaveFile out(dst);
    check(in.open(QIODevice::ReadOnly) && in.size()>0 && out.open(QIODevice::WriteOnly));
    while(in.pos()<in.size()) {
        auto chunk=in.read(1024*1024);
        check(!chunk.isEmpty() && out.write(chunk)==chunk.size());
    }
    check(out.commit());
}
struct Vault {
    QString root;
    QString gate() const { return root+"/lab-key.db"; }
    bool exists() const { return QFileInfo::exists(gate()); }
    QStringList files() const {
        QStringList result;
        check(!root.isEmpty() && QDir().mkpath(root) && QFileInfo(root).isReadable());
        for(auto chain:{"mainnet","testnet","signet","regtest"}) {
            QString dir=root+"/"+chain;
            check(!QFileInfo(dir).isSymLink() && !QFileInfo(dir).isJunction());
            if(!QFileInfo::exists(dir)) continue;
            check(QDir(dir).isReadable());
            for(auto folder:{"wallets","signers"}) {
                QDir d(dir+"/"+folder);
                check(!QFileInfo(d.path()).isSymLink() && !QFileInfo(d.path()).isJunction());
                if(!d.exists()) continue;
                check(d.isReadable());
                for(auto f:d.entryInfoList(QDir::Files|QDir::Hidden|QDir::System)) {
                    if(f.fileName().size()==8) result<<f.absoluteFilePath();
                }
            }
            if(QFileInfo::exists(dir+"/room")) result<<dir+"/room";
        }
        for(auto file:result) {
            QFileInfo f(file);
            check(f.isFile() && !f.isSymLink() && f.isWritable() && f.size()>0);
            for(auto suffix:{"-journal","-wal","-shm"}) check(!QFileInfo::exists(file+suffix));
        }
        return result;
    }
    static bool plain(QString file) {
        QFile f(file);
        check(f.open(QIODevice::ReadOnly));
        return f.read(16)==QByteArray("SQLite format 3\0",16);
    }
    static QByteArray credential(QByteArray pw) {
        check(!pw.isEmpty());
        return "Nunchuk Lab v1:"+pw;
    }
    static QByteArray read(Db &meta) {
        auto key=meta.value("SELECT secret FROM vault");
        check(key.size()==64 && QByteArray::fromHex(key).toHex()==key);
        return "x'"+key+"'";
    }
    void write(QByteArray pw,QByteArray key,int phase) const {
        QTemporaryDir temp(root+"/.setup-XXXXXX");
        check(temp.isValid());
        QString path=temp.filePath("key");
        {
            Db db(path,credential(pw),true);
            db.exec("CREATE TABLE vault(secret TEXT NOT NULL,phase INTEGER NOT NULL)");
            db.value("INSERT INTO vault VALUES(?,?)",{key.mid(2,64),QByteArray::number(phase)});
        }
        {
            Db test(path,credential(pw));
            test.verify();
            check(read(test)==key);
        }
        check(!plain(path));
        replace(path,gate());
    }
    // Commit one verified database at a time. The encrypted marker remains
    // until all replacements succeed, including across interrupted launches.
    void convert(QString file,QByteArray from,QByteArray to) const {
        QTemporaryDir temp(root+"/.convert-XXXXXX");
        check(temp.isValid());
        auto path=temp.filePath("data");
        {
            QFile empty(path); check(empty.open(QIODevice::NewOnly|QIODevice::WriteOnly)); empty.close();
            Db src(file,from);
            src.verify();
            src.value("ATTACH DATABASE ? AS dst KEY ?",{path.toUtf8(),to});
            src.exec("SELECT sqlcipher_export('dst')");
            for(auto name:{"user_version","application_id"})
                src.exec(QByteArray("PRAGMA dst.")+name+"="+src.value(QByteArray("PRAGMA ")+name));
            src.exec("DETACH DATABASE dst");
            Db target(path,to);
            target.verify();
            for(auto query:{"SELECT count(*) FROM sqlite_master","PRAGMA user_version","PRAGMA application_id"})
                check(src.value(query)==target.value(query));
        }
        check(plain(path)==to.isEmpty());
        replace(path,file);
    }
    enum Action { Unlock, Enable, Change, Disable };
    QByteArray run(Action action,QByteArray current,QByteArray next={}) const {
        check(!root.isEmpty() && !QFileInfo(gate()).isSymLink());
        if(action==Enable) {
            check(!exists());
            for(auto file:files()) Db(file,{}).verify();
            QByteArray secret(32,0);
            for(int i=0;i<32;i+=4) {
                auto rnd=QRandomGenerator::system()->generate();
                memcpy(secret.data()+i,&rnd,4);
            }
            write(next,"x'"+secret.toHex()+"'",1);
            current=next;
        }
        QByteArray key;
        {
            Db meta(gate(),credential(current));
            meta.verify();
            key=read(meta);
            auto phase=meta.value("SELECT phase FROM vault");
            check(phase=="0" || phase=="1" || phase=="2");
            if(phase=="0" && action==Disable) {
                for(auto file:files()) Db(file,key).verify();
                meta.exec("UPDATE vault SET phase=2");
                phase="2";
            }
            if(phase=="0" && action==Unlock) return key;
            bool removing=phase=="2";
            for(auto file:files()) {
                if(plain(file)!=removing) {
                    check(phase!="0");
                    convert(file,removing?key:QByteArray(),removing?QByteArray():key);
                }
                Db(file,removing?QByteArray():key).verify();
            }
            if(removing) {
                meta.h.reset();
                check(QFile::remove(gate()));
                return {};
            }
            if(phase=="1") meta.exec("UPDATE vault SET phase=0");
        }
        if(action==Change) write(next,key,0);
        return key;
    }
};
}
