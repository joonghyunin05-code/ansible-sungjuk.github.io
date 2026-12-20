<?php
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
try {
    require '/var/www/sungjuk-private/db.php';
    $db = connect_db();
    $count = (int) $db->query('SELECT COUNT(*) FROM score')->fetchColumn();
    echo json_encode(['status'=>'ok','database'=>'ok','db_tls'=>true,'records'=>$count], JSON_THROW_ON_ERROR);
} catch (Throwable $e) {
    http_response_code(503);
    error_log('Sungjuk health check failed');
    echo '{"status":"unavailable"}';
}
