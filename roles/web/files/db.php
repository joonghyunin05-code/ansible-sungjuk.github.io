<?php
declare(strict_types=1);
function connect_db(): PDO {
    $config = json_decode(file_get_contents('/var/www/sungjuk-private/db.json'), true, 512, JSON_THROW_ON_ERROR);
    $dsn = 'mysql:host=' . $config['host'] . ';port=3306;dbname=sungjuk;charset=utf8mb4';
    $db = new PDO($dsn, $config['user'], $config['password'], [
        PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
        PDO::ATTR_EMULATE_PREPARES => false,
        PDO::ATTR_TIMEOUT => 5,
        PDO::MYSQL_ATTR_SSL_CA => $config['ca'],
        PDO::MYSQL_ATTR_SSL_VERIFY_SERVER_CERT => true
    ]);
    $tls = $db->query("SHOW SESSION STATUS LIKE 'Ssl_cipher'")->fetch();
    if (!$tls || empty($tls['Value'])) {
        throw new RuntimeException('Database TLS is required');
    }
    return $db;
}
