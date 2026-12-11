# Маршруты

- [Заявитель · 159:2021](https://www.figma.com/design/OnJ6d6ydSAZC5rMQIQikBJ/HelpDesk?node-id=159-2021)
- [Исполнитель · 212:5923](https://www.figma.com/design/OnJ6d6ydSAZC5rMQIQikBJ/HelpDesk?node-id=212-5923)
- [Диспетчер · 497:1988](https://www.figma.com/design/OnJ6d6ydSAZC5rMQIQikBJ/HelpDesk?node-id=497-1988)

В flows.json три графа с исходными триггерами и упорядоченными действиями. Переходы могут ссылаться на оверлеи и варианты компонентов. Координаты слоёв сверяются по metadata в design/layers. Интерактивная проверка горячих областей остаётся в GAPS.md.

Подтверждённое расхождение: диспетчерский профиль, стрелка «Уведомления» 520:2700, ON_CLICK → NAVIGATE_TO 212:6531 (исполнитель), INSTANT. Этот переход отмечен excludedFromImplementation.
