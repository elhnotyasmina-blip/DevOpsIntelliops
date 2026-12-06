<?php

namespace App\Modules\Users\Http\Requests;

class ExportUsersRequest extends ListUsersRequest
{
    /**
     * @return array<string, mixed>
     */
    public function rules(): array
    {
        $rules = parent::rules();

        unset($rules['page'], $rules['per_page']);

        return $rules;
    }
}
