# OpenPage Admin PKI

Клиентские сертификаты используются для доступа к административному контуру через mTLS.

## Подготовка хранилища ключей

mkdir -p ~/openpage-backups/admin-pki/clients
chmod 700 ~/openpage-backups/admin-pki
chmod 700 ~/openpage-backups/admin-pki/clients
cd ~/openpage-backups/admin-pki

## Создание CA

Выполняется только при создании нового центра сертификации. При восстановлении использовать существующие ca.key и ca.crt.

openssl genrsa -aes256 -out ca.key 4096
chmod 600 ca.key

openssl req -x509 -new -sha256 \
  -key ca.key \
  -days 3650 \
  -subj "/O=OpenPage/CN=OpenPage Admin CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" \
  -out ca.crt

## Выпуск клиентского сертификата

Скопировать client.ext из репозитория
в директорию clients.

openssl genrsa -out clients/ratcker.key 2048
chmod 600 clients/ratcker.key

openssl req -new \
  -key clients/ratcker.key \
  -subj "/O=OpenPage/OU=Administration/CN=ratcker" \
  -out clients/ratcker.csr

openssl x509 -req \
  -in clients/ratcker.csr \
  -CA ca.crt \
  -CAkey ca.key \
  -CAcreateserial \
  -days 365 \
  -sha256 \
  -extfile clients/client.ext \
  -out clients/ratcker.crt

## Проверка сертификата

openssl verify -purpose sslclient -CAfile ca.crt clients/ratcker.crt

## Экспорт сертификата для браузера

openssl pkcs12 -export \
  -inkey clients/ratcker.key \
  -in clients/ratcker.crt \
  -certfile ca.crt \
  -name "OpenPage Admin — ratcker" \
  -out clients/ratcker.p12

chmod 600 clients/ratcker.p12

Импортировать ratcker.p12 в хранилище личных сертификатов браузера.

## Публикация CA

Публичный сертификат CA хранится в ConfigMap openpage-admin-ca в namespace envoy-gateway-system.

Для генерации манифеста из корня GitOps-репозитория:

kubectl create configmap openpage-admin-ca \
  -n envoy-gateway-system \
  --from-file=ca.crt=$HOME/openpage-backups/admin-pki/ca.crt \
  --dry-run=client -o yaml \
  > infrastructure/envoy-gateway/admin-ca.yml

## Хранение

Приватные ключи, PKCS#12 и файлы состояния CA хранятся вне Git-репозитория.

Срок действия CA: 10 лет.
Срок действия клиентского сертификата: 1 год.
