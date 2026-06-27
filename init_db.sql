-- ═══════════════════════════════════════════════════════════
--  ПРОСТО БАНК — bank_data — обновлённая схема
-- ═══════════════════════════════════════════════════════════

CREATE DATABASE IF NOT EXISTS bank_data
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE bank_data;

-- 1. Роли
CREATE TABLE IF NOT EXISTS roles (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  role_name   VARCHAR(50) NOT NULL UNIQUE,
  description VARCHAR(255)
) ENGINE=InnoDB;

INSERT IGNORE INTO roles (role_name, description) VALUES
  ('admin',      'Администратор системы'),
  ('moderator',  'Операционный модератор'),
  ('polzovatel', 'Зарегистрированный клиент банка'),
  ('ibe',        'Специалист по информационной безопасности');

-- 2. Пользователи
CREATE TABLE IF NOT EXISTS users (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  full_name  VARCHAR(200) NOT NULL,
  phone      VARCHAR(20),
  email      VARCHAR(150),
  role_id    INT NOT NULL DEFAULT 3,
  is_active  TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (role_id) REFERENCES roles(id)
) ENGINE=InnoDB;

-- 3. Учётные данные
CREATE TABLE IF NOT EXISTS credentials (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  user_id       INT NOT NULL UNIQUE,
  login         VARCHAR(100) NOT NULL UNIQUE,
  password_hash VARCHAR(64) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 4. Счета
CREATE TABLE IF NOT EXISTS accounts (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  user_id        INT NOT NULL,
  account_number VARCHAR(20) NOT NULL UNIQUE,
  balance        DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  account_type   ENUM('current','savings','credit') DEFAULT 'current',
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 5. Транзакции
CREATE TABLE IF NOT EXISTS transactions (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  from_account_id INT,
  to_account_id   INT,
  amount          DECIMAL(15,2) NOT NULL,
  description     VARCHAR(500),
  tx_type         ENUM('transfer','deposit','receipt') DEFAULT 'transfer',
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (from_account_id) REFERENCES accounts(id),
  FOREIGN KEY (to_account_id)   REFERENCES accounts(id)
) ENGINE=InnoDB;

-- 6. Кредиты
CREATE TABLE IF NOT EXISTS loans (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  user_id           INT NOT NULL,
  amount            DECIMAL(15,2) NOT NULL,
  interest          DECIMAL(5,2)  NOT NULL DEFAULT 12.00,
  term_months       INT NOT NULL,
  monthly_payment   DECIMAL(15,2),
  start_date        DATE,
  end_date          DATE,
  next_payment_date DATE,
  status            ENUM('pending','approved','rejected','active','closed','overdue') DEFAULT 'pending',
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 6b. Заявки на кредит (анкетные данные)
CREATE TABLE IF NOT EXISTS loan_applications (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  user_id         INT NOT NULL,
  amount          DECIMAL(15,2) NOT NULL,
  term_months     INT NOT NULL,
  monthly_income  DECIMAL(15,2) NOT NULL,
  employment_type VARCHAR(100),
  purpose         VARCHAR(500),
  status          ENUM('pending','approved','rejected') DEFAULT 'pending',
  moderator_note  TEXT,
  created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at    DATETIME,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 6c. График списаний по кредиту
CREATE TABLE IF NOT EXISTS loan_schedule (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  loan_id      INT NOT NULL,
  payment_num  INT NOT NULL,
  due_date     DATE NOT NULL,
  amount       DECIMAL(15,2) NOT NULL,
  principal    DECIMAL(15,2),
  interest_amt DECIMAL(15,2),
  paid         TINYINT(1) DEFAULT 0,
  paid_at      DATETIME,
  FOREIGN KEY (loan_id) REFERENCES loans(id)
) ENGINE=InnoDB;

-- 7. Журнал модератора
CREATE TABLE IF NOT EXISTS moderator_logs (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  user_id    INT,
  action     VARCHAR(100),
  details    TEXT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 8. События безопасности
CREATE TABLE IF NOT EXISTS security_events (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  user_id     INT,
  event_type  VARCHAR(100),
  description TEXT,
  created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 9. Запросы на сброс пароля
CREATE TABLE IF NOT EXISTS password_resets (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  user_id      INT NOT NULL,
  reason       TEXT,
  status       ENUM('pending','approved','rejected') DEFAULT 'pending',
  created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at DATETIME,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 10. Шаблоны переводов
CREATE TABLE IF NOT EXISTS transfer_templates (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  user_id           INT NOT NULL,
  to_account_number VARCHAR(20) NOT NULL,
  description       VARCHAR(500),
  amount            DECIMAL(15,2),
  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- 11. Запросы на изменение данных профиля
CREATE TABLE IF NOT EXISTS profile_change_requests (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  user_id        INT NOT NULL,
  field_name     ENUM('phone','email','full_name') NOT NULL,
  old_value      VARCHAR(255),
  new_value      VARCHAR(255) NOT NULL,
  status         ENUM('pending','approved','rejected') DEFAULT 'pending',
  moderator_note TEXT,
  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP,
  processed_at   DATETIME,
  FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- ═══════════════════════════════════════════════════════════
--  ТЕСТОВЫЕ ДАННЫЕ
-- ═══════════════════════════════════════════════════════════

INSERT IGNORE INTO users (id, full_name, phone, email, role_id, is_active) VALUES
  (1, 'Администратор Системы',      '+79001110000', 'admin@prostobank.ru',   1, 1),
  (2, 'Иванов Иван Иванович',       '+79002220001', 'ivanov@mail.ru',        2, 1),
  (3, 'Петрова Мария Сергеевна',    '+79003330002', 'petrova@mail.ru',       3, 1),
  (4, 'Сидоров Алексей Викторович', '+79004440003', 'sidorov@mail.ru',       4, 1);

-- ⚠️  Хэши вычислены через Python hashlib.sha256 — совпадают с app.py
INSERT IGNORE INTO credentials (user_id, login, password_hash) VALUES
  (1, 'admin2026',      'f84a1c0698017ae7de3c212d9aea66d3acf0e36820a7ec6fc9ff79363faff1be'),
  (2, 'moderator2026',  '559cb4d7916f4606a6b98e904a3f8cdcff90e9a7b390bec2f337585539942dbd'),
  (3, 'polzovatel2026', 'd3f9df6f32d540f518673903c6e23eb281f1467e1dfa79e1dee164a2b2807c66'),
  (4, 'ibe2026',        '9f49d29298a5fc93e81d43fe7274869fe04a283e947917e1af894f468fabf7bd');

INSERT IGNORE INTO accounts (user_id, account_number, balance, account_type) VALUES
  (3, '40817800000000000001', 125000.00, 'current'),
  (3, '40817800000000000002',  50000.00, 'savings'),
  (2, '40817800000000000010',      0.00, 'current');

INSERT IGNORE INTO transactions (from_account_id, to_account_id, amount, description, tx_type) VALUES
  (1, 2, 5000.00,  'Пополнение счёта', 'deposit'),
  (1, 2, 12000.00, 'Оплата услуг', 'transfer'),
  (2, 1, 3000.00,  'Возврат средств', 'transfer');

INSERT IGNORE INTO loans (user_id, amount, interest, term_months, monthly_payment, start_date, end_date, next_payment_date, status) VALUES
  (3, 200000.00, 15.50, 24, 9862.22, '2024-01-01', '2026-01-01', '2024-02-01', 'active');