/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  io.swagger.annotations.ApiModel
 *  io.swagger.annotations.ApiModelProperty
 */
package com.ssafy.api.request;

import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;

@ApiModel(value="UserLoginPostRequest")
public class UserLoginPostReq {
    @ApiModelProperty(name="\uc720\uc800 ID", example="ssafy_web")
    String id;
    @ApiModelProperty(name="\uc720\uc800 Password", example="your_password")
    String password;

    public String getId() {
        return this.id;
    }

    public String getPassword() {
        return this.password;
    }

    public void setId(String id) {
        this.id = id;
    }

    public void setPassword(String password) {
        this.password = password;
    }
}

