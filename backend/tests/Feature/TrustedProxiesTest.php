<?php

namespace Tests\Feature;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use Tests\Concerns\ConfiguresInternalApi;
use Tests\TestCase;

/**
 * Vraie IP de l'utilisateur derriere le frontend (config app.trusted_proxies) :
 * pour le journal d'audit et la limite de connexions par IP.
 */
class TrustedProxiesTest extends TestCase
{
    use ConfiguresInternalApi;

    protected function tearDown(): void
    {
        parent::tearDown();

        $this->setInternalApi(null);
    }

    public function test_the_real_ip_is_read_from_the_frontend_proxy(): void
    {
        $this->defineIpRoute();

        // Requete relayee par le frontend (nginx, reseau Docker prive)
        $this->withServerVariables(['REMOTE_ADDR' => '172.18.0.5'])
            ->withHeader('X-Forwarded-For', '41.250.10.7')
            ->get('/test-ip')
            ->assertSee('41.250.10.7');
    }

    public function test_a_caller_outside_the_docker_networks_cannot_choose_its_ip(): void
    {
        $this->defineIpRoute();

        $this->withServerVariables(['REMOTE_ADDR' => '8.8.8.8'])
            ->withHeader('X-Forwarded-For', '1.2.3.4')
            ->get('/test-ip')
            ->assertSee('8.8.8.8')
            ->assertDontSee('1.2.3.4');
    }

    public function test_the_forwarded_host_is_never_trusted(): void
    {
        $this->defineIpRoute();

        // nginx ne fixe pas X-Forwarded-Host : une valeur envoyee par le client serait crue
        $this->withServerVariables(['REMOTE_ADDR' => '172.18.0.5'])
            ->withHeader('X-Forwarded-Host', 'evil.example.com')
            ->get('/test-host')
            ->assertDontSee('evil.example.com');
    }

    public function test_the_internal_container_trusts_no_proxy(): void
    {
        // Agents sur backend-net : pas de proxy, un agent ne choisit pas l'IP du journal
        $this->setInternalApi(true);
        $this->refreshApplication();
        $this->defineIpRoute();

        $this->withServerVariables(['REMOTE_ADDR' => '172.18.0.9'])
            ->withHeader('X-Forwarded-For', '41.250.10.7')
            ->get('/test-ip')
            ->assertSee('172.18.0.9');
    }

    private function defineIpRoute(): void
    {
        Route::get('/test-ip', fn (Request $request) => (string) $request->ip());
        Route::get('/test-host', fn (Request $request) => $request->getHost());
    }
}
