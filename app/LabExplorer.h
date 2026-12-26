#pragma once
#include <QRegularExpression>
#include <QString>
#include <QUrl>

// Transaction links open only the user's own Mempool, never the public site.
namespace LabExplorer {
inline QString normalize(QString address) {
    address = address.trimmed();
    while (address.endsWith('/')) address.chop(1);
    return address;
}
inline bool valid(const QString &address) {
    const QString value = normalize(address);
    if (value.isEmpty()) return true;  // links disabled
    const QUrl url(value, QUrl::StrictMode);
    return url.isValid() && !url.host().isEmpty() && url.userInfo().isEmpty()
           && !url.hasQuery() && !url.hasFragment()
           && !url.host().contains("mempool.space", Qt::CaseInsensitive)
           && (url.scheme() == "http" || url.scheme() == "https");
}
inline QString txUrl(const QString &address, const QString &txid, const QString &network) {
    static const QRegularExpression pattern("\\A[0-9a-fA-F]{64}\\z");
    const QString base = normalize(address);
    if (base.isEmpty() || !valid(base) || !pattern.match(txid).hasMatch()) return {};
    return base + network + "/tx/" + txid;
}
}
