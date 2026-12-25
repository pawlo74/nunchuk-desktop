#pragma once
#include <QByteArray>
inline QByteArray &labDatabaseKey() {
    static QByteArray key;
    return key;
}
