<?php
declare(strict_types=1);
function h(string $v): string { return htmlspecialchars($v, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8'); }
$q = isset($_GET['q']) && is_string($_GET['q']) ? trim($_GET['q']) : '';
if (strlen($q) > 100) { http_response_code(400); exit('검색어가 너무 깁니다.'); }
$rows = []; $summary = ['n'=>0,'avg_score'=>null]; $failed = false;
try {
    require '/var/www/sungjuk-private/db.php';
    $db = connect_db();
    $summary = $db->query('SELECT COUNT(*) AS n, ROUND(AVG((korean+english+math)/3.0),2) AS avg_score FROM score')->fetch();
    $stmt = $db->prepare('SELECT student_no,name,korean,english,math,ROUND((korean+english+math)/3.0,2) AS average FROM score WHERE student_no LIKE ? OR name LIKE ? ORDER BY student_no LIMIT 200');
    $stmt->execute(['%'.$q.'%', '%'.$q.'%']);
    $rows = $stmt->fetchAll();
} catch (Throwable $e) {
    http_response_code(503); $failed = true; error_log('Sungjuk dashboard query failed');
}
?>
<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>성적 관리 시스템</title><link rel="stylesheet" href="/style.css"></head>
<body>
<header><div class="wrap"><div class="brand">SUNGJUK <span>ACADEMIC</span></div><nav><a href="/">성적 현황</a><a href="/health.php">시스템 상태</a></nav></div></header>
<main class="wrap"><section class="intro"><p class="eyebrow">실습용 학사 관리</p><h1>성적 현황</h1><p>학생별 과목 성적과 평균을 확인합니다. 실습용 가명 데이터만 사용합니다.</p></section>
<?php if ($failed): ?><div class="alert">현재 데이터베이스에 연결할 수 없습니다. 관리자에게 문의하세요.</div>
<?php else: ?>
<section class="stats"><article><span>전체 학생</span><strong><?=h((string)$summary['n'])?><small> 명</small></strong></article><article><span>전체 평균</span><strong><?=h($summary['avg_score'] === null ? '-' : (string)$summary['avg_score'])?><small> 점</small></strong></article><article><span>DB 연결</span><strong class="ok">정상</strong><small>TLS 인증서 검증</small></article></section>
<section class="panel"><div class="panelhead"><div><h2>학생 성적</h2><p>검색 결과 최대 200명</p></div><form method="get"><label for="q" class="sr-only">학번 또는 이름</label><input name="q" id="q" maxlength="100" value="<?=h($q)?>" placeholder="학번 또는 이름"><button>검색</button><a href="/">초기화</a></form></div>
<div class="scroll"><table><thead><tr><th>학번</th><th>이름</th><th>국어</th><th>영어</th><th>수학</th><th>평균</th></tr></thead><tbody>
<?php foreach ($rows as $r): ?><tr><td><?=h((string)$r['student_no'])?></td><td><?=h((string)$r['name'])?></td><td><?=h((string)$r['korean'])?></td><td><?=h((string)$r['english'])?></td><td><?=h((string)$r['math'])?></td><td class="average"><?=h((string)$r['average'])?></td></tr><?php endforeach; ?>
<?php if (!$rows): ?><tr><td colspan="6">검색 결과가 없습니다.</td></tr><?php endif; ?>
</tbody></table></div></section>
<?php endif; ?>
<footer>RHEL 9 · Apache · PHP-FPM · MariaDB | 운영 환경에서는 별도 인증 및 접근제어가 필요합니다.</footer></main></body></html>
