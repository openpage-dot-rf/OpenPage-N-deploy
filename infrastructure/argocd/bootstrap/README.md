# Установка Argo CD
Выполняется после установки Cilium и настройки CoreDNS.

## Установка

helm repo add argo https://argoproj.github.io/argo-helm
helm repo update

helm upgrade --install argocd argo/argo-cd \
  --namespace argocd \
  --create-namespace \
  --version 10.18.2 \
  -f values.yml \
  --wait --timeout 10m

## Подключение GitOps-репозитория

kubectl apply -f root-application.yml

## Получение первоначального пароля

Логин: admin.
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 -d; echo

## Локальный доступ

kubectl -n argocd port-forward svc/argocd-server 8080:80

Адрес: http://localhost:8080

После развёртывания Envoy Gateway и настройки mTLS:
https://argocd.админ.опенпейч.рф