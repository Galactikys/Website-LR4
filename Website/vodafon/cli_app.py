"""
ВодаФон – Консольное приложение с REST API
Модифицировано для использования WSGI-приложения в качестве источника данных
"""

import requests
import json
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path

# ─────────────────────────────────────────────────────────────────────────────
#  НАСТРОЙКИ
# ─────────────────────────────────────────────────────────────────────────────

API_BASE_URL = "http://localhost:8080/api"

# Локальный кэш для маппинга порядковых номеров консоли к ID в БД
_id_mapping = {
    'tariff': {},
    'user': {},
    'worker': {},
}

def _get_local_id(entity_type, server_id):
    """Получить локальный порядковый номер по ID сервера"""
    reverse_map = {v: k for k, v in _id_mapping[entity_type].items()}
    return reverse_map.get(server_id, server_id)

def _get_server_id(entity_type, local_id):
    """Получить ID сервера по локальному порядковому номеру"""
    return _id_mapping[entity_type].get(local_id, local_id)

def _rebuild_mapping(entity_type, items):
    """Пересчитать маппинг порядковых номеров"""
    _id_mapping[entity_type] = {i+1: item['id'] for i, item in enumerate(items)}


# ─────────────────────────────────────────────────────────────────────────────
#  КЛАССЫ СУЩНОСТЕЙ
# ─────────────────────────────────────────────────────────────────────────────

class Tariff:
    def __init__(self, name="", price=0, traffic="", calls="", sms="", internet_limit=True, server_id=None):
        self.server_id = server_id
        self.name = name
        self.price = price
        self.traffic = traffic
        self.calls = calls
        self.sms = sms
        self.internet_limit = internet_limit

    def __str__(self):
        limit = "Да" if self.internet_limit else "Нет"
        local_id = _get_local_id('tariff', self.server_id) if self.server_id else "?"
        return (f"ID:{local_id} | {self.name} | {self.price} руб. | "
                f"Трафик:{self.traffic} ГБ | Звонки:{self.calls} мин. | "
                f"СМС:{self.sms} | Ограничение:{limit}")

    @staticmethod
    def from_dict(data):
        return Tariff(
            name=data["name"],
            price=data["price"],
            traffic=data["traffic_gb"],
            calls=data["calls_min"],
            sms=data["sms_count"],
            internet_limit=bool(data["internet_limit"]),
            server_id=data["id"]
        )


class Worker:
    def __init__(self, surname="", name="", patronymic="", worker_code="", login="", password="", server_id=None):
        self.server_id = server_id
        self.surname = surname
        self.name = name
        self.patronymic = patronymic
        self.worker_code = worker_code
        self.login = login
        self.password = password

    def full_name(self):
        return f"{self.surname} {self.name} {self.patronymic}".strip()

    def __str__(self):
        local_id = _get_local_id('worker', self.server_id) if self.server_id else "?"
        return f"ID:{local_id} | {self.full_name()} | Код:{self.worker_code} | Логин:{self.login}"


class User:
    def __init__(self, phone="", surname="", name="", patronymic="", region="", tariff_id=None, server_id=None):
        self.server_id = server_id
        self.phone = phone
        self.surname = surname
        self.name = name
        self.patronymic = patronymic
        self.region = region
        self.tariff_id = tariff_id

    def full_name(self):
        return f"{self.surname} {self.name} {self.patronymic}".strip()

    def __str__(self):
        local_id = _get_local_id('user', self.server_id) if self.server_id else "?"
        return (f"ID:{local_id} | {self.full_name()} | Тел:{self.phone} | "
                f"Регион:{self.region} | Тариф ID:{self.tariff_id}")

    @staticmethod
    def from_dict(data):
        return User(
            phone=data["phone"],
            surname=data["surname"],
            name=data["name"],
            patronymic=data["patronymic"],
            region=data["region"],
            tariff_id=data["tariff_id"],
            server_id=data["id"]
        )


# ─────────────────────────────────────────────────────────────────────────────
#  ГЛАВНЫЙ КЛАСС
# ─────────────────────────────────────────────────────────────────────────────

class VodafonSystem:

    def __init__(self, api_url=API_BASE_URL):
        self.api_url = api_url
        self._current_worker = None

    # ════════════════════════════════════════════════════════════════════════
    #  РАБОТА С РАБОТНИКАМИ
    # ════════════════════════════════════════════════════════════════════════

    def show_workers(self):
        try:
            response = requests.get(f"{self.api_url}/workers")
            response.raise_for_status()
            workers = response.json()
            _rebuild_mapping('worker', workers)
            
            if not workers:
                print("\n  Список работников пуст.")
                return
            
            print("\n" + "=" * 80)
            print("  СПИСОК РАБОТНИКОВ")
            print("=" * 80)
            for idx, w_data in enumerate(workers, 1):
                w = Worker(
                    surname=w_data["surname"],
                    name=w_data["name"],
                    patronymic=w_data["patronymic"],
                    worker_code=w_data["worker_code"],
                    login=w_data["login"],
                    server_id=w_data["id"]
                )
                print(f"  {w}")
            print("=" * 80)
        except Exception as e:
            print(f"\n  Ошибка при загрузке работников: {e}")

    def add_worker(self):
        print("\n" + "=" * 80)
        print("  ДОБАВЛЕНИЕ РАБОТНИКА")
        print("=" * 80)
        
        surname = input("  Фамилия: ").strip()
        name = input("  Имя: ").strip()
        patronymic = input("  Отчество: ").strip()
        worker_code = input("  Код работника: ").strip()
        login = input("  Логин: ").strip()
        password = input("  Пароль: ").strip()
        
        try:
            data = {
                "surname": surname,
                "name": name,
                "patronymic": patronymic,
                "worker_code": worker_code,
                "login": login,
                "password": password
            }
            response = requests.post(f"{self.api_url}/workers", json=data)
            response.raise_for_status()
            print(f"\n  Работник '{name} {surname}' добавлен.")
        except Exception as e:
            print(f"\n  Ошибка при добавлении работника: {e}")

    def edit_worker(self):
        self.show_workers()
        try:
            local_id = int(input("\n  ID работника для редактирования: "))
            response = requests.get(f"{self.api_url}/workers")
            workers = response.json()
            _rebuild_mapping('worker', workers)
            
            if local_id < 1 or local_id > len(workers):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('worker', local_id)
            w_data = next((w for w in workers if w["id"] == server_id), None)
            
            if not w_data:
                print("  Работник не найден.")
                return
            
            print(f"\n  Редактирование: {w_data['name']} {w_data['surname']}")
            print("  Оставьте пустым, чтобы не менять:")
            
            surname = input(f"  Фамилия ({w_data['surname']}): ").strip() or w_data['surname']
            name = input(f"  Имя ({w_data['name']}): ").strip() or w_data['name']
            patronymic = input(f"  Отчество ({w_data['patronymic']}): ").strip() or w_data['patronymic']
            worker_code = input(f"  Код ({w_data['worker_code']}): ").strip() or w_data['worker_code']
            login = input(f"  Логин ({w_data['login']}): ").strip() or w_data['login']
            
            data = {
                "surname": surname,
                "name": name,
                "patronymic": patronymic,
                "worker_code": worker_code,
                "login": login
            }
            response = requests.put(f"{self.api_url}/workers/{server_id}", json=data)
            response.raise_for_status()
            print(f"\n  Работник отредактирован.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def delete_worker(self):
        self.show_workers()
        try:
            local_id = int(input("\n  ID работника для удаления: "))
            response = requests.get(f"{self.api_url}/workers")
            workers = response.json()
            _rebuild_mapping('worker', workers)
            
            if local_id < 1 or local_id > len(workers):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('worker', local_id)
            response = requests.delete(f"{self.api_url}/workers/{server_id}")
            response.raise_for_status()
            print(f"\n  Работник удален.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    # ════════════════════════════════════════════════════════════════════════
    #  РАБОТА С ТАРИФАМИ
    # ════════════════════════════════════════════════════════════════════════

    def show_tariffs(self):
        try:
            response = requests.get(f"{self.api_url}/tariffs")
            response.raise_for_status()
            tariffs = response.json()
            _rebuild_mapping('tariff', tariffs)
            
            if not tariffs:
                print("\n  Список тарифов пуст.")
                return
            
            print("\n" + "=" * 80)
            print("  СПИСОК ТАРИФОВ")
            print("=" * 80)
            for idx, t_data in enumerate(tariffs, 1):
                t = Tariff.from_dict(t_data)
                print(f"  {t}")
            print("=" * 80)
        except Exception as e:
            print(f"\n  Ошибка при загрузке тарифов: {e}")

    def add_tariff(self):
        print("\n" + "=" * 80)
        print("  ДОБАВЛЕНИЕ ТАРИФА")
        print("=" * 80)
        
        try:
            name = input("  Название: ").strip()
            price = float(input("  Цена (руб.): "))
            traffic = float(input("  Трафик (ГБ): "))
            calls = int(input("  Минуты звонков: "))
            sms = int(input("  Количество СМС: "))
            internet_limit = input("  Ограничение интернета? (да/нет): ").lower() in ["да", "yes", "y", "1"]
            
            data = {
                "name": name,
                "price": price,
                "traffic_gb": traffic,
                "calls_min": calls,
                "sms_count": sms,
                "internet_limit": 1 if internet_limit else 0
            }
            response = requests.post(f"{self.api_url}/tariffs", json=data)
            response.raise_for_status()
            print(f"\n  Тариф '{name}' добавлен.")
        except ValueError:
            print("  Ошибка: Введите корректные данные.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def edit_tariff(self):
        self.show_tariffs()
        try:
            local_id = int(input("\n  ID тарифа для редактирования: "))
            response = requests.get(f"{self.api_url}/tariffs")
            tariffs = response.json()
            _rebuild_mapping('tariff', tariffs)
            
            if local_id < 1 or local_id > len(tariffs):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('tariff', local_id)
            t_data = next((t for t in tariffs if t["id"] == server_id), None)
            
            if not t_data:
                print("  Тариф не найден.")
                return
            
            print(f"\n  Редактирование: {t_data['name']}")
            print("  Оставьте пустым, чтобы не менять:")
            
            name = input(f"  Название ({t_data['name']}): ").strip() or t_data['name']
            price = input(f"  Цена ({t_data['price']}): ").strip()
            traffic = input(f"  Трафик ({t_data['traffic_gb']}): ").strip()
            calls = input(f"  Звонки ({t_data['calls_min']}): ").strip()
            sms = input(f"  СМС ({t_data['sms_count']}): ").strip()
            
            price = float(price) if price else t_data['price']
            traffic = float(traffic) if traffic else t_data['traffic_gb']
            calls = int(calls) if calls else t_data['calls_min']
            sms = int(sms) if sms else t_data['sms_count']
            
            data = {
                "name": name,
                "price": price,
                "traffic_gb": traffic,
                "calls_min": calls,
                "sms_count": sms,
                "internet_limit": t_data['internet_limit']
            }
            response = requests.put(f"{self.api_url}/tariffs/{server_id}", json=data)
            response.raise_for_status()
            print(f"\n  Тариф отредактирован.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def delete_tariff(self):
        self.show_tariffs()
        try:
            local_id = int(input("\n  ID тарифа для удаления: "))
            response = requests.get(f"{self.api_url}/tariffs")
            tariffs = response.json()
            _rebuild_mapping('tariff', tariffs)
            
            if local_id < 1 or local_id > len(tariffs):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('tariff', local_id)
            response = requests.delete(f"{self.api_url}/tariffs/{server_id}")
            response.raise_for_status()
            print(f"\n  Тариф удален.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    # ════════════════════════════════════════════════════════════════════════
    #  РАБОТА С ПОЛЬЗОВАТЕЛЯМИ
    # ════════════════════════════════════════════════════════════════════════

    def show_users(self):
        try:
            response = requests.get(f"{self.api_url}/users")
            response.raise_for_status()
            users = response.json()
            _rebuild_mapping('user', users)
            
            if not users:
                print("\n  Список пользователей пуст.")
                return
            
            print("\n" + "=" * 80)
            print("  СПИСОК ПОЛЬЗОВАТЕЛЕЙ")
            print("=" * 80)
            for idx, u_data in enumerate(users, 1):
                u = User.from_dict(u_data)
                print(f"  {u}")
            print("=" * 80)
        except Exception as e:
            print(f"\n  Ошибка при загрузке пользователей: {e}")

    def add_user(self):
        print("\n" + "=" * 80)
        print("  ДОБАВЛЕНИЕ ПОЛЬЗОВАТЕЛЯ")
        print("=" * 80)
        
        try:
            phone = input("  Телефон: ").strip()
            surname = input("  Фамилия: ").strip()
            name = input("  Имя: ").strip()
            patronymic = input("  Отчество: ").strip()
            region = input("  Регион: ").strip()
            
            response = requests.get(f"{self.api_url}/tariffs")
            tariffs = response.json()
            _rebuild_mapping('tariff', tariffs)
            
            if tariffs:
                print("\n  Доступные тарифы:")
                for idx, t in enumerate(tariffs, 1):
                    print(f"    {idx}. {t['name']}")
                try:
                    tariff_choice = int(input("  Выберите тариф (0 - пропустить): "))
                    if 0 < tariff_choice <= len(tariffs):
                        tariff_id = tariffs[tariff_choice - 1]["id"]
                    else:
                        tariff_id = None
                except ValueError:
                    tariff_id = None
            else:
                tariff_id = None
            
            data = {
                "phone": phone,
                "surname": surname,
                "name": name,
                "patronymic": patronymic,
                "region": region,
                "tariff_id": tariff_id
            }
            response = requests.post(f"{self.api_url}/users", json=data)
            response.raise_for_status()
            print(f"\n  Пользователь '{name} {surname}' добавлен.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def edit_user(self):
        self.show_users()
        try:
            local_id = int(input("\n  ID пользователя для редактирования: "))
            response = requests.get(f"{self.api_url}/users")
            users = response.json()
            _rebuild_mapping('user', users)
            
            if local_id < 1 or local_id > len(users):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('user', local_id)
            u_data = next((u for u in users if u["id"] == server_id), None)
            
            if not u_data:
                print("  Пользователь не найден.")
                return
            
            print(f"\n  Редактирование: {u_data['name']} {u_data['surname']}")
            print("  Оставьте пустым, чтобы не менять:")
            
            phone = input(f"  Телефон ({u_data['phone']}): ").strip() or u_data['phone']
            surname = input(f"  Фамилия ({u_data['surname']}): ").strip() or u_data['surname']
            name = input(f"  Имя ({u_data['name']}): ").strip() or u_data['name']
            patronymic = input(f"  Отчество ({u_data['patronymic']}): ").strip() or u_data['patronymic']
            region = input(f"  Регион ({u_data['region']}): ").strip() or u_data['region']
            
            tariff_id = u_data['tariff_id']
            
            data = {
                "phone": phone,
                "surname": surname,
                "name": name,
                "patronymic": patronymic,
                "region": region,
                "tariff_id": tariff_id
            }
            response = requests.put(f"{self.api_url}/users/{server_id}", json=data)
            response.raise_for_status()
            print(f"\n  Пользователь отредактирован.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def delete_user(self):
        self.show_users()
        try:
            local_id = int(input("\n  ID пользователя для удаления: "))
            response = requests.get(f"{self.api_url}/users")
            users = response.json()
            _rebuild_mapping('user', users)
            
            if local_id < 1 or local_id > len(users):
                print("  Неверный ID.")
                return
            
            server_id = _get_server_id('user', local_id)
            response = requests.delete(f"{self.api_url}/users/{server_id}")
            response.raise_for_status()
            print(f"\n  Пользователь удален.")
        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    # ════════════════════════════════════════════════════════════════════════
    #  ЗАЯВКИ НА СМЕНУ ДАННЫХ
    # ════════════════════════════════════════════════════════════════════════

    def show_requests(self):

        try:
            response = requests.get(f"{self.api_url}/requests")
            response.raise_for_status()
            requests_data = response.json()

            if not requests_data:
                print("\n  Список заявок пуст.")
                return

            print("\n" + "=" * 80)
            print("  ЗАЯВКИ НА СМЕНУ ДАННЫХ")
            print("=" * 80)

            for req in requests_data:

                user_response = requests.get(f"{self.api_url}/users/{req['user_id']}")
                user_data = user_response.json() if user_response.status_code == 200 else None

                user_name = f"{user_data['surname']} {user_data['name']}" if user_data else f"ID:{req['user_id']}"


                status_display = req['status']
                if req['status'] == 'На рассмотрении':
                    status_display = f"{req['status']}"
                elif req['status'] == 'Принято':
                    status_display = f"{req['status']}"
                elif req['status'] == 'Отказано':
                    status_display = f"{req['status']}"

                print(f"  ID:{req['id']} | {user_name} | {req['purpose']} | {status_display}")

            print("=" * 80)

        except Exception as e:
            print(f"\n  Ошибка при загрузке заявок: {e}")

    def edit_request(self):

        self.show_requests()

        try:
            req_id = int(input("\n  ID заявки для обработки: "))

            response = requests.get(f"{self.api_url}/requests/{req_id}")
            if response.status_code == 404:
                print("  Заявка не найдена.")
                return

            response.raise_for_status()
            request_data = response.json()

            if request_data['status'] != 'На рассмотрении':
                print(f"  Заявка уже обработана. Статус: {request_data['status']}")
                return

            user_response = requests.get(f"{self.api_url}/users/{request_data['user_id']}")
            user_response.raise_for_status()
            user_data = user_response.json()

            tariffs_response = requests.get(f"{self.api_url}/tariffs")
            tariffs = tariffs_response.json()
            tariff_map = {t['id']: t['name'] for t in tariffs}

            print("\n" + "=" * 80)
            print(f"  ЗАЯВКА №{request_data['id']}")
            print("=" * 80)
            print(f"  ПОЛЬЗОВАТЕЛЬ:")
            print(f"    ФИО: {user_data['surname']} {user_data['name']} {user_data['patronymic']}")
            print(f"    Телефон: {user_data['phone']}")
            print(f"    Регион: {user_data['region']}")
            print(f"    Тариф: {tariff_map.get(user_data['tariff_id'], 'Не выбран')}")
            print(f"\n  Тип заявки: {request_data['purpose']}")
            print(f"  Статус: {request_data['status']}")

            if request_data['old_value']:
                print(f"  Старое значение: {request_data['old_value']}")
            if request_data['new_value']:
                print(f"  Новое значение: {request_data['new_value']}")

            print("=" * 80)

            print("\n  Выберите действие:")
            print("    1. Принять заявку")
            print("    2. Отказать в заявке")
            print("    0. Назад")

            choice = input("\n  Ваш выбор: ").strip()

            if choice == "1":

                update_data = {"status": "Принято"}
                response = requests.put(f"{self.api_url}/requests/{req_id}", json=update_data)
                response.raise_for_status()
                print(f"\n  ✅ Заявка №{req_id} ПРИНЯТА.")

            elif choice == "2":

                update_data = {"status": "Отказано"}
                response = requests.put(f"{self.api_url}/requests/{req_id}", json=update_data)
                response.raise_for_status()
                print(f"\n  ❌ Заявка №{req_id} ОТКЛОНЕНА.")

            elif choice == "0":
                return
            else:
                print("  Ошибка: Неверный выбор.")

        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    def delete_request(self):

        self.show_requests()

        try:
            req_id = int(input("\n  ID заявки для удаления: "))

            response = requests.get(f"{self.api_url}/requests/{req_id}")
            if response.status_code == 404:
                print("  Заявка не найдена.")
                return
            response.raise_for_status()

            confirm = input(f"  Удалить заявку №{req_id}? (да/нет): ").strip().lower()
            if confirm in ['да', 'yes', 'y', '1', '+']:
                response = requests.delete(f"{self.api_url}/requests/{req_id}")
                response.raise_for_status()
                print(f"  Заявка №{req_id} удалена.")
            else:
                print("  Удаление отменено.")

        except ValueError:
            print("  Ошибка: Введите число.")
        except Exception as e:
            print(f"\n  Ошибка: {e}")

    # ════════════════════════════════════════════════════════════════════════
    #  ДАННЫЕ
    # ════════════════════════════════════════════════════════════════════════

    def export_data(self):

        filename = input("  Имя файла для экспорта (без расширения): ").strip()
        if not filename:
            print("  Ошибка: Имя файла не может быть пустым.")
            return

        if not filename.endswith('.json'):
            filename += '.json'

        print("\n  Экспорт данных...")

        try:
            tariffs_response = requests.get(f"{self.api_url}/tariffs")
            tariffs_response.raise_for_status()

            users_response = requests.get(f"{self.api_url}/users")
            users_response.raise_for_status()

            workers_response = requests.get(f"{self.api_url}/workers")
            workers_response.raise_for_status()

            export_data = {
                "export_date": datetime.now().isoformat(),
                "tariffs": tariffs_response.json(),
                "users": users_response.json(),
                "workers": workers_response.json()
            }

            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2)

            print(f"  Данные выгружены в файл: {filename}")

        except Exception as e:
            print(f"\n  Ошибка при выгрузке: {e}")

    def import_data(self):

        filename = input("  Имя файла для импорта: ").strip()

        if not filename:
            print("  Ошибка: Имя файла не может быть пустым.")
            return

        if not filename.endswith('.json'):
            filename += '.json'

        print("\n  Импорт данных...")

        try:
            with open(filename, 'r', encoding='utf-8') as f:
                import_data = json.load(f)

            if not all(key in import_data for key in ['tariffs', 'users', 'workers']):
                print("  Ошибка: Неверный формат файла.")
                return

            tariffs_response = requests.get(f"{self.api_url}/tariffs")
            tariffs_response.raise_for_status()
            existing_tariffs = tariffs_response.json()

            workers_response = requests.get(f"{self.api_url}/workers")
            workers_response.raise_for_status()
            existing_workers = workers_response.json()

            users_response = requests.get(f"{self.api_url}/users")
            users_response.raise_for_status()
            existing_users = users_response.json()

            added_tariffs = 0
            added_workers = 0
            added_users = 0

            existing_tariff_names = {t['name'] for t in existing_tariffs}

            for tariff in import_data['tariffs']:
                if tariff['name'] in existing_tariff_names:
                    continue

                tariff_copy = {k: v for k, v in tariff.items() if k != 'id'}
                try:
                    response = requests.post(f"{self.api_url}/tariffs", json=tariff_copy)
                    response.raise_for_status()
                    added_tariffs += 1
                    existing_tariff_names.add(tariff['name'])
                except Exception:
                    pass

            tariffs_response = requests.get(f"{self.api_url}/tariffs")
            current_tariffs = tariffs_response.json()
            tariff_name_to_id = {t['name']: t['id'] for t in current_tariffs}

            existing_worker_logins = {w['login'] for w in existing_workers}
            existing_worker_codes = {w['worker_code'] for w in existing_workers}

            for worker in import_data['workers']:
                if worker['login'] in existing_worker_logins or worker['worker_code'] in existing_worker_codes:
                    continue

                worker_copy = {k: v for k, v in worker.items() if k not in ['id', 'password_hash', 'is_admin']}
                if 'password' not in worker_copy:
                    worker_copy['password'] = 'default123'
                try:
                    response = requests.post(f"{self.api_url}/workers", json=worker_copy)
                    response.raise_for_status()
                    added_workers += 1
                    existing_worker_logins.add(worker['login'])
                    existing_worker_codes.add(worker['worker_code'])
                except Exception:
                    pass

            existing_phones = {u['phone'] for u in existing_users}

            for user in import_data['users']:
                if user['phone'] in existing_phones:
                    continue

                user_copy = {k: v for k, v in user.items() if k != 'id'}

                if user_copy.get('tariff_id') and import_data['tariffs']:
                    old_tariff = next((t for t in import_data['tariffs'] if t['id'] == user_copy['tariff_id']), None)
                    if old_tariff and old_tariff['name'] in tariff_name_to_id:
                        user_copy['tariff_id'] = tariff_name_to_id[old_tariff['name']]
                    else:
                        user_copy['tariff_id'] = None
                else:
                    user_copy['tariff_id'] = None

                try:
                    response = requests.post(f"{self.api_url}/users", json=user_copy)
                    response.raise_for_status()
                    added_users += 1
                    existing_phones.add(user['phone'])
                except Exception:
                    pass

            response = requests.get(f"{self.api_url}/tariffs")
            _rebuild_mapping('tariff', response.json())
            response = requests.get(f"{self.api_url}/users")
            _rebuild_mapping('user', response.json())
            response = requests.get(f"{self.api_url}/workers")
            _rebuild_mapping('worker', response.json())

            print(
                f"  Импорт завершён. Добавлено: тарифов - {added_tariffs}, сотрудников - {added_workers}, пользователей - {added_users}")

        except FileNotFoundError:
            print(f"  Ошибка: Файл '{filename}' не найден.")
        except json.JSONDecodeError:
            print("  Ошибка: Неверный формат JSON.")
        except Exception as e:
            print(f"  Ошибка при импорте: {e}")


# ─────────────────────────────────────────────────────────────────────────────
#  ГЛАВНОЕ МЕНЮ
# ─────────────────────────────────────────────────────────────────────────────

def main():
    system = VodafonSystem()

    print("\n" + "=" * 80)
    print("  ВодаФон – Консольное приложение")
    print("  Работает с REST API WSGI-приложения")
    print("=" * 80)
    print(f"  API базовый URL: {API_BASE_URL}")
    print("=" * 80)

    while True:
        print("\n" + "=" * 80)
        print("  ГЛАВНОЕ МЕНЮ")
        print("=" * 80)
        print("  РАБОТНИКИ:")
        print("    1. Список работников")
        print("    2. Добавить работника")
        print("    3. Редактировать работника")
        print("    4. Удалить работника")
        print("  ТАРИФЫ:")
        print("    5. Список тарифов")
        print("    6. Добавить тариф")
        print("    7. Редактировать тариф")
        print("    8. Удалить тариф")
        print("  ПОЛЬЗОВАТЕЛИ:")
        print("    9. Список пользователей")
        print("   10. Добавить пользователя")
        print("   11. Редактировать пользователя")
        print("   12. Удалить пользователя")
        print("  ЗАЯВКИ:")
        print("   13. Список заявок")
        print("   14. Обработать заявку")
        print("   15. Удалить заявку")
        print("  ДАННЫЕ:")
        print("   16. Экспорт")
        print("   17. Импорт")
        print("  ВЫХОД:")
        print("    0. Выход")
        print("=" * 80)

        choice = input("\n  Ваш выбор: ").strip()

        if choice == "1":
            system.show_workers()
        elif choice == "2":
            system.add_worker()
        elif choice == "3":
            system.edit_worker()
        elif choice == "4":
            system.delete_worker()
        elif choice == "5":
            system.show_tariffs()
        elif choice == "6":
            system.add_tariff()
        elif choice == "7":
            system.edit_tariff()
        elif choice == "8":
            system.delete_tariff()
        elif choice == "9":
            system.show_users()
        elif choice == "10":
            system.add_user()
        elif choice == "11":
            system.edit_user()
        elif choice == "12":
            system.delete_user()
        elif choice == "13":
            system.show_requests()
        elif choice == "14":
            system.edit_request()
        elif choice == "15":
            system.delete_request()
        elif choice == "16":
            system.export_data()
        elif choice == "17":
            system.import_data()
        elif choice == "0":
            print("\n  До свидания!")
            break
        else:
            print("  Ошибка: Неверный пункт меню.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Приложение прервано пользователем.")
    except Exception as e:
        print(f"\n\n  Критическая ошибка: {e}")
