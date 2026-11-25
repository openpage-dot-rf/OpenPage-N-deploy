# Sealed Secrets

Контроллер устанавливается через Argo CD.

## Получение публичного сертификата

kubeseal --controller-name sealed-secrets --controller-namespace sealed-secrets --fetch-cert >openpage-sealed-secrets.pem

## Резервное копирование ключей

kubectl -n sealed-secrets get secrets \
  -l sealedsecrets.bitnami.com/sealed-secrets-key \
  -o yaml | age -p -o sealed-secrets-keys.yaml.age

Зашифрованную резервную копию хранить вне Git-репозитория.
Резервное копирование необходимо повторять после генерации новых ключей контроллером.

## Восстановление ключей

Выполняется до первой синхронизации Application sealed-secrets

kubectl create namespace sealed-secrets

age -d sealed-secrets-keys.yaml.age | kubectl apply -f -

После восстановления ключей:

argocd app sync sealed-secrets


## Проверка SealedSecret

kubeseal --controller-name sealed-secrets --controller-namespace sealed-secrets --validate < secret.yml
