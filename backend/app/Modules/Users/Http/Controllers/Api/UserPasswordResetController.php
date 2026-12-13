<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ManageUserStatusRequest;
use App\Modules\Users\Models\User;
use App\Modules\Users\Services\UserPasswordResetService;
use Illuminate\Http\JsonResponse;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;

class UserPasswordResetController
{
    public function __construct(
        private readonly UserPasswordResetService $passwordResets,
    ) {}

    public function store(
        ManageUserStatusRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $result = $this->passwordResets->requestReset(
            $user,
            $admin,
            $request,
        );

        try {
            $result['user']->sendPasswordResetNotification(
                $result['token']
            );
        } catch (TransportExceptionInterface) {
            return response()->json([
                'message' => 'The password reset email could not be sent.',
                'reset_link_sent' => false,
            ], 503);
        }

        return response()->json([
            'message' => 'Password reset link sent successfully.',
            'reset_link_sent' => true,
        ]);
    }
}
