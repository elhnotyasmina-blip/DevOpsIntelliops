<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ManageUserStatusRequest;
use App\Modules\Users\Http\Resources\UserDetailResource;
use App\Modules\Users\Models\User;
use App\Modules\Users\Notifications\UserInvitationNotification;
use App\Modules\Users\Services\UserStatusService;
use Illuminate\Http\JsonResponse;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;

class UserStatusController
{
    public function __construct(
        private readonly UserStatusService $statuses,
    ) {}

    public function deactivate(
        ManageUserStatusRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $target = $this->statuses->deactivate(
            $user,
            $admin,
            $request,
        );

        $target->load('creator');

        return response()->json([
            'message' => 'User deactivated successfully.',
            'data' => new UserDetailResource($target),
        ]);
    }

    public function reactivate(
        ManageUserStatusRequest $request,
        string $user,
    ): JsonResponse {
        $admin = $request->user();

        abort_unless($admin instanceof User, 401);

        $result = $this->statuses->reactivate(
            $user,
            $admin,
            $request,
        );

        $target = $result['user'];
        $token = $result['token'];

        $invitationSent = null;

        $message = 'User reactivated successfully.';

        if ($token !== null) {
            try {
                $target->notify(
                    new UserInvitationNotification($token)
                );

                $invitationSent = true;

                $message = 'User reactivated. A new invitation has been sent.';
            } catch (TransportExceptionInterface) {
                $invitationSent = false;

                $message = 'User reactivated, but the invitation email could not be sent.';
            }
        }

        $target->load('creator');

        return response()->json([
            'message' => $message,
            'data' => new UserDetailResource($target),
            'invitation_sent' => $invitationSent,
        ]);
    }
}
