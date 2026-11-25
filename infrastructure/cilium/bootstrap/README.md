# Установка Cilium
Выполняется после инициализации Kubernetes и подключения нод.
## Установка

helm repo add cilium https://helm.cilium.io/
helm repo update

helm upgrade --install cilium cilium/cilium \
  --namespace kube-system \
  --version 1.20.5 \
  -f values.yml \
  --wait --timeout 10m


## Проверка

kubectl -n kube-system get pods -l k8s-app=cilium
kubectl get nodes -o wide

Все ноды должны перейти в состояние Ready.