import smtplib
from email.mime.text import MIMEText

# Данные из Mailtrap (Sandbox)
SMTP_SERVER = "sandbox.smtp.mailtrap.io"
SMTP_PORT = 2525
SMTP_USER = "fd680536c07607"
SMTP_PASSWORD = "8e585eb55cad4fp"

def send_verification_email(to_email: str, token: str):
    # Ссылка на страницу подтверждения (фронтенд)
    verify_link = f"http://localhost:5173/src/pages/verify-email.html?token={token}"

    # Создаем письмо
    msg = MIMEText(f"Пожалуйста, подтвердите ваш email, перейдя по ссылке: {verify_link}")
    msg['Subject'] = "Подтверждение Email - Сборник Рецептов"
    msg['From'] = "noreply@recipes.com"
    msg['To'] = to_email

    # Отправляем
    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        print(f"[EMAIL] Письмо успешно отправлено на {to_email}")
    except Exception as e:
        print(f"[EMAIL] Ошибка отправки: {e}")
        # Для отладки, если Mailtrap недоступен, выводим ссылку в консоль
        print(f"[EMAIL] Ссылка для подтверждения: {verify_link}")