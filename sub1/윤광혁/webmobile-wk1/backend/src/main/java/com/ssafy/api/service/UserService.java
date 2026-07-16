/*
 * Decompiled with CFR 0.152.
 */
package com.ssafy.api.service;

import com.ssafy.api.request.UserRegisterPostReq;
import com.ssafy.api.request.UserUpdatePatchReq;
import com.ssafy.db.entity.User;

public interface UserService {
    public User createUser(UserRegisterPostReq var1);

    public User getUserByUserId(String var1);

    public boolean existsByUserId(String var1);

    public User updateUser(String var1, UserUpdatePatchReq var2);

    public void deleteUser(String var1);

    public User getUserById(Long var1);
}

