# Временно: ролаут для спуливания новы образов бэка и фронта опенпейч-платформы
kubectl -n openpage-platform rollout restart deployment/backend
kubectl -n openpage-platform rollout restart deployment/frontend