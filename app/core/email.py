import smtplib
from email.mime.text import MIMEText

# Данные для Яндекса
SMTP_SERVER = "smtp.yandex.ru"
SMTP_PORT = 465
SMTP_USER = "mo.kseni@yandex.ru"
SMTP_PASSWORD = "yhtsovppamdkdsgu"

def send_verification_email(to_email: str, token: str):
    verify_link = f"http://localhost:5173/src/pages/verify-email.html?token={token}"
    # Всегда выводим ссылку в консоль для отладки
    print(f"[EMAIL] Ссылка для подтверждения: {verify_link}")

    msg = MIMEText(f"Пожалуйста, подтвердите ваш email, перейдя по ссылке: {verify_link}")
    msg['Subject'] = "Подтверждение Email - Сборник Рецептов"
    msg['From'] = SMTP_USER
    msg['To'] = to_email

    try:
        # Используем SMTP_SSL для порта 465
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        print(f"[EMAIL] Письмо успешно отправлено на {to_email}")
    except Exception as e:
        print(f"[EMAIL] Ошибка отправки: {e}")
        # Оставляем вывод ссылки в консоль на случай проблем с сетью
        print(f"[EMAIL] Ссылка для подтверждения: {verify_link}")