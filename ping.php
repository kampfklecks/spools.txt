<?php
// === CONFIGURE DEFAULT PORTS HERE ===
// Bambu Lab: 8883 (MQTT), 990 (FTPS) | Klipper/OctoPrint: 80, 7125
$DEFAULT_PORTS =;
$TIMEOUT_SEC   = 1.5;
// ====================================

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store, no-cache, must-revalidate');

$raw = trim($_GET['ip'] ?? '');
$host = preg_replace('#^https?://#i', '', $raw);
$host = preg_replace('#/.*$#', '', $host);

$customPorts = [];
if (strpos($host, ':') !== false) {
    [$host, $pStr] = explode(':', $host, 2);
    if (ctype_digit($pStr)) $customPorts[] = (int)$pStr;
}

if (!empty($_GET['ports'])) {
    foreach (explode(',', $_GET['ports']) as $p) {
        $p = trim($p);
        if (ctype_digit($p) && (int)$p > 0 && (int)$p <= 65535) {
            $customPorts[] = (int)$p;
        }
    }
}

if (!filter_var($host, FILTER_VALIDATE_IP) && !preg_match('/^[a-zA-Z0-9.-]+$/', $host)) {
    http_response_code(400);
    echo json_encode(['online' => false, 'error' => 'Invalid IP or host']);
    exit;
}

$ports = !empty($customPorts) ? array_unique($customPorts) : $DEFAULT_PORTS;
$online = false;
$activePort = null;

foreach ($ports as $port) {
    $fp = @fsockopen($host, $port, $errno, $errstr, $TIMEOUT_SEC);
    if ($fp) {
        fclose($fp);
        $online = true;
        $activePort = $port;
        break;
    }
}

echo json_encode([
    'online' => $online,
    'port'   => $activePort
]);
