import csv
import datetime
import os

import mysql.connector
from colorama import Fore, Style, init
from dotenv import load_dotenv
from flask import Flask, render_template, request
from mysql.connector import Error
from prettytable import PrettyTable

load_dotenv()

app = Flask(__name__)
init(autoreset=True)

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_DB = os.getenv("MYSQL_DB", "sensor_esp")
MYSQL_USER = os.getenv("MYSQL_USER", "dba_user")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
ALLOWED_TABLES = {"datos_sensor_dht22", "datos_sensor_dht11"}

if not MYSQL_PASSWORD:
    print("[WARN] MYSQL_PASSWORD no está definida. Conectando sin contraseña.")
    print("[WARN] Define MYSQL_PASSWORD en .env para producción.")


def read_csv_data(filename):
    candidates = [filename]
    if filename.endswith(".csv") and not filename.endswith("_backup.csv"):
        candidates.append(f"{filename[:-4]}_backup.csv")
    for candidate in candidates:
        try:
            with open(f"data/{candidate}") as f:
                return list(csv.DictReader(f))
        except FileNotFoundError:
            continue
    return []


def read_db_data(table_name, limit=100):
    if table_name not in ALLOWED_TABLES:
        raise ValueError(f"Table {table_name} not allowed")
    try:
        connection = mysql.connector.connect(
            host=MYSQL_HOST,
            database=MYSQL_DB,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD
        )
        if connection.is_connected():
            cursor = connection.cursor()
            cursor.execute(
                f"SELECT fecha, temperatura, humedad FROM {table_name} "
                "ORDER BY id DESC LIMIT %s",
                (limit,),
            )
            rows = [
                {
                    'Fecha': fecha.strftime("%Y-%m-%d %H:%M:%S")
                    if hasattr(fecha, "strftime") else str(fecha),
                    'Temperatura (°C)': temperatura,
                    'Humedad (%)': humedad,
                }
                for fecha, temperatura, humedad in cursor.fetchall()
            ]
            cursor.close()
            connection.close()
            return rows
    except Error as e:
        print(f"Error al leer de la base de datos: {e}")
    return []


def save_to_csv(data, filename):
    os.makedirs('data', exist_ok=True)
    with open(f'data/{filename}', 'a', newline='') as csvfile:
        fieldnames = ['Sensor', 'Temperatura (°C)', 'Humedad (%)', 'Fecha']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        if csvfile.tell() == 0:
            writer.writeheader()
        writer.writerow(data)


def save_to_db(data, table_name):
    try:
        connection = mysql.connector.connect(
            host=MYSQL_HOST,
            database=MYSQL_DB,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD
        )
        if connection.is_connected():
            cursor = connection.cursor()
            if table_name not in ALLOWED_TABLES:
                raise ValueError(f"Table {table_name} not allowed")
            insert_query = f"INSERT INTO {table_name} (fecha, temperatura, humedad) VALUES (%s, %s, %s)"
            cursor.execute(insert_query, (data['Fecha'], data['Temperatura (°C)'], data['Humedad (%)']))
            connection.commit()
            cursor.close()
            connection.close()
            return True
    except Error as e:
        print(f"Error al conectar a la base de datos: {e}")
        return False


@app.route('/datos_sensor/', methods=['POST'])
def datos_sensor():
    if request.method == 'POST':
        data = request.json
        print(data)

        required_keys = (
            "temperatura_dht22",
            "humedad_dht22",
            "temperatura_dht11",
            "humedad_dht11",
        )
        if not all(k in data for k in required_keys):
            return "Datos incompletos", 400

        fecha_hora_actual = datetime.datetime.now()
        fecha_hora_formateada = fecha_hora_actual.strftime("%Y-%m-%d %H:%M:%S")

        temperatura_dht22 = data['temperatura_dht22']
        humedad_dht22 = data['humedad_dht22']
        temperatura_dht11 = data['temperatura_dht11']
        humedad_dht11 = data['humedad_dht11']

        table = PrettyTable()
        campo_sensor = Fore.BLUE + "Sensor"
        campo_temp = Fore.BLUE + "Temperatura (°C)"
        campo_humedad = Fore.BLUE + "Humedad (%)" + Style.RESET_ALL
        table.field_names = [campo_sensor, campo_temp, campo_humedad]
        ext_temp = f"{Fore.GREEN}{temperatura_dht22:.1f}"
        ext_hum = f"{Fore.GREEN}{humedad_dht22:.1f}" + Style.RESET_ALL
        int_temp = f"{Fore.CYAN}{temperatura_dht11:.1f}"
        int_hum = f"{Fore.CYAN}{humedad_dht11:.1f}" + Style.RESET_ALL
        table.add_row(["Exterior", ext_temp, ext_hum])
        table.add_row(["Interior", int_temp, int_hum])
        print(table)

        data_dht22 = {
            'Sensor': 'Exterior',
            'Temperatura (°C)': temperatura_dht22,
            'Humedad (%)': humedad_dht22,
            'Fecha': fecha_hora_formateada
        }

        data_dht11 = {
            'Sensor': 'Interior',
            'Temperatura (°C)': temperatura_dht11,
            'Humedad (%)': humedad_dht11,
            'Fecha': fecha_hora_formateada
        }

        if not save_to_db(data_dht22, 'datos_sensor_dht22'):
            save_to_csv(data_dht22, 'datos_sensor_dht22_backup.csv')

        if not save_to_db(data_dht11, 'datos_sensor_dht11'):
            save_to_csv(data_dht11, 'datos_sensor_dht11_backup.csv')

        return 'Datos recibidos y almacenados con éxito.'


@app.route('/sensor', methods=['POST'])
def sensor():
    """Compatibilidad con el firmware de un solo sensor (sensor.ino)."""
    data = request.get_json(silent=True) or {}
    temperatura = data.get('temperature')
    if temperatura is None:
        return "Datos incompletos", 400

    fecha_hora_formateada = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    registro = {
        'Sensor': 'Exterior',
        'Temperatura (°C)': temperatura,
        'Humedad (%)': None,
        'Fecha': fecha_hora_formateada,
    }

    if not save_to_db(registro, 'datos_sensor_dht22'):
        save_to_csv(registro, 'datos_sensor_dht22_backup.csv')

    return 'Datos recibidos y almacenados con éxito.'


@app.route('/')
def index():
    data_dht22 = read_db_data('datos_sensor_dht22') or read_csv_data('datos_sensor_dht22.csv')
    data_dht11 = read_db_data('datos_sensor_dht11') or read_csv_data('datos_sensor_dht11.csv')
    return render_template('index.html', data_dht22=data_dht22, data_dht11=data_dht11)


if __name__ == '__main__':
    host = os.getenv("FLASK_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_PORT", "8000"))
    app.run(host=host, port=port, debug=False)
