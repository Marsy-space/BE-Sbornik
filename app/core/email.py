import smtplib
from email.mime.text import MIMEText
from app.core.config import settings

# Данные для Яндекса
SMTP_SERVER = "smtp.yandex.ru"
SMTP_PORT = 465
SMTP_USER = settings.SMTP_USER
SMTP_PASSWORD = settings.SMTP_PASSWORD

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


def send_password_reset_email(to_email: str, token: str):
    reset_link = f"http://localhost:5173/src/pages/reset-password/reset-password.html?token={token}"
    print(f"[EMAIL] Ссылка для сброса пароля: {reset_link}")

    msg = MIMEText(
        f"Для сброса пароля перейдите по ссылке (действует 15 минут): {reset_link}"
    )
    msg['Subject'] = "Сброс пароля - Сборник Рецептов"
    msg['From'] = SMTP_USER
    msg['To'] = to_email

    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        print(f"[EMAIL] Письмо успешно отправлено на {to_email}")
    except Exception as e:
        print(f"[EMAIL] Ошибка отправки: {e}")
        print(f"[EMAIL] Ссылка для сброса пароля: {reset_link}")