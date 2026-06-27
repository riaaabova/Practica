-- Миграция: таблица для запросов ИБ на удаление пользователей
CREATE TABLE IF NOT EXISTS ibe_delete_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    requester_id INT NOT NULL COMMENT 'ID ИБ-специалиста',
    target_user_id INT NOT NULL COMMENT 'ID пользователя под удаление',
    status ENUM('pending','approved','rejected') DEFAULT 'pending',
    created_at DATETIME DEFAULT NOW(),
    processed_at DATETIME NULL,
    FOREIGN KEY (requester_id) REFERENCES users(id),
    FOREIGN KEY (target_user_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
