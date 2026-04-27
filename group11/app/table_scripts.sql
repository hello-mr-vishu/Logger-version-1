create database if not exists logi_db;
use logi_db;

CREATE TABLE IF NOT EXISTS warehouses(
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) not null,
    address_line VARCHAR(255) not null,
    country VARCHAR(100) not null,
    city VARCHAR(100) not null,
    state VARCHAR(100) not null,
    postal_code VARCHAR(20) not null,
    capacity_kg INT not null,
    operating_hours VARCHAR(100),
    is_active BOOLEAN default TRUE
);

create table if not exists users(
    id int primary key auto_increment,
    name varchar(30) not null default 'UNKNOWN',
    email varchar(130) unique not null,
    password_hash varchar(255) not null,
    role enum('CUSTOMER','STAFF') NOT NULL default 'CUSTOMER',
    warehouse_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP NULL,
    FOREIGN KEY(warehouse_id) references warehouses(id)
);

CREATE TABLE IF NOT EXISTS addresses(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT not null,
    label VARCHAR(100),
    street VARCHAR(255) not null,
    city VARCHAR(100) not null,
    state VARCHAR(100) not null,
    postal_code VARCHAR(20) not null,
    country VARCHAR(100) not null,
    is_default BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT current_timestamp,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS customer_profiles(
    user_id INT primary key,
    full_name VARCHAR(255),
    phone VARCHAR(20),
    default_address_id INT,
    notification_preference ENUM('EMAIL','SMS','BOTH'),
    FOREIGN KEY (user_id) references users(id),
    FOREIGN KEY (default_address_id) REFERENCES addresses(id)
    );

CREATE TABLE IF NOT EXISTS carriers(
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(255) not null,
    contact_email VARCHAR(255) not null,
    contact_phone VARCHAR(20) not null,
    service_type ENUM('GROUND','EXPRESS','OVERNIGHT') not null,
    is_active BOOLEAN DEFAULT TRUE,
    warehouse_id int not null,
    foreign key(warehouse_id) references warehouses(id)
);

CREATE TABLE IF NOT EXISTS vehicles(
    id INT AUTO_INCREMENT PRIMARY KEY,
    carrier_id INT not null,
    vehicle_type ENUM('VAN','TRUCK','FREIGHT') not null,
    capacity_kg INT not null,
    status ENUM('AVAILABLE','IN_USE','MAINTENANCE') not null,
    license_plate VARCHAR(50),
    FOREIGN KEY (carrier_id) REFERENCES carriers(id)
);

CREATE TABLE IF NOT EXISTS shipments(
    id INT AUTO_INCREMENT PRIMARY KEY,
    tracking_number VARCHAR(100) UNIQUE not null,
    customer_id INT not null,
    pickup_address TEXT not null,
    delivery_address TEXT not null,
    pickup_address_id int not null,
    delivery_address_id int not null,
    warehouse_id INT,
    carrier_id INT NULL,
    vehicle_id INT NULL,
    weight_kg DECIMAL(10,2) not null,
    dimensions_cm JSON,
    category VARCHAR(100),
    status VARCHAR(50),
    estimated_delivery_date DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    assigned_at TIMESTAMP NULL,
    delivered_at TIMESTAMP NULL,
    FOREIGN KEY(customer_id) REFERENCES users(id),
	FOREIGN KEY(pickup_address_id) REFERENCES addresses(id),
	FOREIGN KEY(delivery_address_id) REFERENCES addresses(id),
    FOREIGN KEY(warehouse_id) REFERENCES warehouses(id),
    FOREIGN KEY(carrier_id) REFERENCES carriers(id),
    FOREIGN KEY(vehicle_id) REFERENCES vehicles(id)
);

CREATE TABLE shipment(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    tracking_number VARCHAR(50),
    category VARCHAR(50),
    preferred_delivery_date TIMESTAMP not null default CURRENT_TIMESTAMP,
    weight FLOAT,
    pickup_address TEXT,
    delivery_address TEXT,
    pickup_address_id int not null,
    delivery_address_id int not null,
    dimensions JSON,
    warehouse_id INT,
    rejected_warehouses JSON,
    status ENUM(
        'PENDING',
        'ASSIGNED',
        'REASSIGNED',
        'PICKED_UP',
        'IN_TRANSIT',
        'DELIVERED'
    ) DEFAULT 'PENDING',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY(pickup_address_id) REFERENCES addresses(id),
	FOREIGN KEY(delivery_address_id) REFERENCES addresses(id)
);

CREATE TABLE IF NOT EXISTS shipment_events(
    id INT AUTO_INCREMENT PRIMARY KEY,
    shipment_id int not null,
    old_status VARCHAR(50) not null,
    new_status VARCHAR(50) not null,    
    notes TEXT,
    updated_by INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (shipment_id) REFERENCES shipments(id),
    FOREIGN KEY (updated_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS notifications(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT not null,
    shipment_id INT not null,
    type ENUM('STATUS_CHANGE','REMINDER','DELAY'),
    status ENUM('QUEUED','SENT','FAILED'),
    sent_at TIMESTAMP NULL,
    retry_count INT DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY(shipment_id) REFERENCES shipments(id)
);

CREATE TABLE IF NOT EXISTS audit_log(
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(255) not null,
    resource_type VARCHAR(100),
    resource_id INT,
    ip_address VARCHAR(45),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS warehouse_staff(
    user_id INT,
    warehouse_id INT,
    PRIMARY KEY (user_id,warehouse_id),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id)
);




CREATE INDEX idx_status ON shipments(status);

CREATE INDEX idx_created_at ON shipments(created_at);

CREATE INDEX idx_delivery_date ON shipments(estimated_delivery_date);





